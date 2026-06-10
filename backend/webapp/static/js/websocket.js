let ws = null;
let currentUserId = null;
const pendingRequests = new Map(); // 存储待响应的请求: msg_id -> {resolve, reject, timer}

// --- 日志辅助 ---
function log(msg) {
    const box = document.getElementById('log-box');
    if (!box) return;
    const time = new Date().toLocaleTimeString();
    box.innerHTML += `<div>[${time}] ${msg}</div>`;
    box.scrollTop = box.scrollHeight;
}

// --- WebSocket 逻辑 ---
function connectWebSocket(userId) {
    if (ws) {
        log("WS 已存在，先关闭旧连接...");
        ws.close();
    }

    // 动态获取主机名，支持局域网 IP 访问
    // 如果当前页面是 http，则用 ws；如果是 https，则用 wss
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.hostname;
    const port = window.location.port; // 使用当前页面的端口
    const wsUrl = `${protocol}//${host}:${port}/ws/user/connect?user_id=${userId}`;
    
    log(`正在连接到 ${wsUrl}...`);

    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        log("WebSocket 连接成功!");
        updateStatus(true);
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            
            // 检查是否是请求响应 (通过 msg_id)
            if (data.msg_id && pendingRequests.has(data.msg_id)) {
                const { resolve, timer } = pendingRequests.get(data.msg_id);
                clearTimeout(timer);
                pendingRequests.delete(data.msg_id);
                resolve(data);
                // 不再继续处理，除非有特殊需求
                return;
            }
            
            if (data.type === 'notification') {
                // 业务通知
                log(`🔔 [通知] ${data.message}`);
                alert(data.message); // 弹窗提醒
            } else if (data.type === 'service_list_response') {
                 // 服务列表响应
                 log(`收到服务列表 (${data.services.length} 个服务)`);
                 if (window.renderServices) {
                     window.renderServices(data.services);
                 }
            } else {
                // 其他消息
                log(`📩 收到消息: ${JSON.stringify(data, null, 2)}`);
            }
        } catch (e) {
            log("收到非JSON消息: " + event.data);
        }
    };

    ws.onclose = (event) => {
        log(`WebSocket 连接断开 (code: ${event.code})`);
        updateStatus(false);
        ws = null;
    };

    ws.onerror = (error) => {
        log("WebSocket 发生错误");
        console.error(error);
    };
}

function disconnectWS() {
    if (ws) ws.close();
}

function reconnectWS() {
    if (currentUserId) {
        connectWebSocket(currentUserId);
    } else {
        alert("请先登录获取 User ID");
    }
}

function updateStatus(isConnected) {
    const statusSpan = document.getElementById('ws-status');
    if (!statusSpan) return;
    if (isConnected) {
        statusSpan.innerText = "已连接";
        statusSpan.className = "status connected";
    } else {
        statusSpan.innerText = "未连接";
        statusSpan.className = "status disconnected";
    }
}

/**
 * 发送 WebSocket 请求并等待响应
 * @param {string} type 消息类型
 * @param {object} data 数据载荷
 * @param {number} timeout 超时时间(ms)
 * @returns {Promise}
 */
function sendRequest(type, data = {}, timeout = 5000) {
    return new Promise((resolve, reject) => {
        if (!ws || ws.readyState !== WebSocket.OPEN) {
            reject(new Error("WebSocket 未连接"));
            return;
        }

        const msgId = Date.now() + Math.random().toString(36).substr(2, 9);
        const payload = {
            type: type,
            msg_id: msgId,
            ...data
        };

        const timer = setTimeout(() => {
            if (pendingRequests.has(msgId)) {
                pendingRequests.delete(msgId);
                reject(new Error("请求超时"));
            }
        }, timeout);

        pendingRequests.set(msgId, { resolve, reject, timer });
        
        try {
            ws.send(JSON.stringify(payload));
        } catch (e) {
            clearTimeout(timer);
            pendingRequests.delete(msgId);
            reject(e);
        }
    });
}
