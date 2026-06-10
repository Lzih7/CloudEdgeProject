async function fetchServices() {
    const container = document.getElementById('services-list');
    container.innerHTML = "加载中...";
    
    // 优先尝试 WebSocket
    if (ws && ws.readyState === WebSocket.OPEN) {
        console.log("Using WebSocket to fetch services...");
        try {
            const data = await sendRequest("get_service_list");
            if (data.status === 'success') {
                renderServices(data.services);
            } else {
                container.innerHTML = "加载失败: " + JSON.stringify(data);
            }
        } catch (e) {
            container.innerHTML = "请求错误: " + e.message;
        }
        return;
    }

    try {
        // 通过通用代理访问云端服务列表
        const response = await fetch('/api/services/list');
        const data = await response.json();
        
        if (data.status === 'success') {
            renderServices(data.services);
        } else {
            container.innerHTML = "加载失败: " + JSON.stringify(data);
        }
    } catch (error) {
        container.innerHTML = "请求错误: " + error.message;
    }
}

function renderServices(services) {
    const container = document.getElementById('services-list');
    container.innerHTML = "";
    
    if (!services || services.length === 0) {
        container.innerHTML = "暂无可用服务";
        return;
    }
    
    const ul = document.createElement('ul');
    ul.style.listStyle = "none";
    ul.style.padding = "0";
    
    services.forEach(svc => {
        const li = document.createElement('li');
        li.style.border = "1px solid #eee";
        li.style.margin = "10px 0";
        li.style.padding = "10px";
        li.style.borderRadius = "5px";
        li.style.backgroundColor = "#fff";
        
        // 构建参数输入区域
        let inputsHtml = '';
        let requiredParams = [];
        
        if (svc.params_schema && svc.params_schema.required && svc.params_schema.required.length > 0) {
            requiredParams = svc.params_schema.required;
            inputsHtml = `<div style="margin-top: 10px;">`;
            requiredParams.forEach(param => {
                // 如果是 user_id，自动填入当前用户ID
                let value = "";
                if (param === "user_id" && currentUserId) {
                    value = currentUserId;
                }
                
                inputsHtml += `
                    <div style="margin-bottom: 5px;">
                        <label style="display:inline-block; width:80px; font-size:12px;">${param}:</label>
                        <input type="text" id="input-${svc.id}-${param}" value="${value}" style="width: 150px;">
                    </div>
                `;
            });
            inputsHtml += `</div>`;
        } else {
            inputsHtml = `<div style="margin-top: 10px; color: #999; font-size: 12px;">无需参数</div>`;
        }

        // 结果显示区域 ID
        const resultBoxId = `result-${svc.id}`;
        const contentId = `content-${svc.id}`;
        const toggleBtnId = `toggle-btn-${svc.id}`;

        li.innerHTML = `
            <div style="display: flex; justify-content: space-between; align-items: flex-start;">
                <div>
                    <div style="font-weight: bold; font-size: 16px;">${svc.name}</div>
                    <div style="color: #666; font-size: 12px; margin: 5px 0;">${svc.description || '无描述'}</div>
                    <div style="font-family: monospace; color: #888; font-size: 11px;">
                        ID: ${svc.id} | Method: ${svc.method} <br>
                        URL: ${svc.url}
                    </div>
                </div>
                <div>
                    <button id="${toggleBtnId}" onclick="toggleService('${svc.id}')"
                            style="background-color: #6c757d; color: white; border: none; padding: 5px 10px; border-radius: 3px; cursor: pointer; margin-right: 5px; font-size: 12px;">
                        收起
                    </button>
                    <button onclick="executeService('${svc.id}', '${svc.url}', '${svc.method}', '${requiredParams.join(',')}')" 
                            style="background-color: #007bff; color: white; border: none; padding: 5px 15px; border-radius: 3px; cursor: pointer;">
                        执行
                    </button>
                </div>
            </div>
            <div id="${contentId}" style="display: block;">
                ${inputsHtml}
                <div id="${resultBoxId}" style="margin-top: 10px; font-size: 12px; color: #333; display: none; background: #f9f9f9; padding: 5px;"></div>
            </div>
        `;
        ul.appendChild(li);
    });
    
    container.appendChild(ul);
}

function toggleService(serviceId) {
    const content = document.getElementById(`content-${serviceId}`);
    const btn = document.getElementById(`toggle-btn-${serviceId}`);
    if (content.style.display === 'none') {
        content.style.display = 'block';
        btn.innerText = '收起';
    } else {
        content.style.display = 'none';
        btn.innerText = '展开';
    }
}

async function executeService(serviceId, serviceUrl, method, paramsStr) {
    const resultBox = document.getElementById(`result-${serviceId}`);
    resultBox.style.display = 'block';
    resultBox.innerHTML = "执行中...";
    resultBox.style.color = "#333";

    try {
        const params = {};
        if (paramsStr) {
            const keys = paramsStr.split(',');
            for (const key of keys) {
                const inputId = `input-${serviceId}-${key}`;
                const val = document.getElementById(inputId).value;
                if (!val) {
                    resultBox.innerHTML = `错误: 请输入参数 ${key}`;
                    resultBox.style.color = "red";
                    return;
                }
                params[key] = val;
            }
        }

        // 显示发送的数据
        const requestDataStr = JSON.stringify(params, null, 2);
        const requestDisplay = `<strong>发送数据:</strong><pre>${requestDataStr}</pre><hr style="border:0; border-top:1px dashed #ccc; margin:10px 0;">`;
        resultBox.innerHTML = `${requestDisplay}<div>执行中...</div>`;

        let data;
        
        // WebSocket 方式
        if (method === 'WS') {
            // serviceUrl 存储了消息类型 (e.g. "unlock_bike")
            data = await sendRequest(serviceUrl, params);
        } else {
            // 兼容旧 HTTP 方式 (虽然已被废弃)
             // 构造请求
            const subpath = serviceUrl.replace(/^\/api\//, '');
            let url = `/api_proxy/${subpath}`;
            if (!method) method = 'POST';

            if (method === 'GET') {
                const qs = new URLSearchParams(params).toString();
                if (qs) url += `?${qs}`;
            }

            const options = {
                method: method,
                headers: { 'Content-Type': 'application/json' }
            };

            if (method === 'POST' || method === 'PUT') {
                options.body = JSON.stringify(params);
            }

            const response = await fetch(url, options);
            data = await response.json();
        }
        
        resultBox.innerHTML = `${requestDisplay}<strong>执行结果:</strong><pre>${JSON.stringify(data, null, 2)}</pre>`;
        
    } catch (error) {
        resultBox.innerHTML = "请求错误: " + error.message;
        resultBox.style.color = "red";
    }
}

// 监听 Tab 切换，如果切换到服务 Tab 且已登录，则加载服务
document.addEventListener('DOMContentLoaded', () => {
    // 绑定 Tab 点击事件
    const servicesTabLink = document.querySelector("a[onclick*='services-tab']");
    if (servicesTabLink) {
        servicesTabLink.addEventListener('click', () => {
            // 简单判断是否登录 (通过是否有 user_id)
            if (currentUserId) {
                fetchServices();
            } else {
                document.getElementById('services-list').innerHTML = "请先登录以查看服务列表";
            }
        });
    }
});
