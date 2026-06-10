// --- 用户登录逻辑 ---
async function login() {
    const username = document.getElementById('username').value;
    const password = document.getElementById('password').value;
    const resultDiv = document.getElementById('login-result');
    
    resultDiv.innerText = "登录中...";
    
    try {
        // 直接访问云端接口 (因为现在页面和后端同源，不需要代理了)
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });
        
        const data = await response.json();
        resultDiv.innerText = "结果: " + JSON.stringify(data);

        if (data.status === 'success') {
            // 登录成功，启动 WebSocket 连接
            currentUserId = data.user_id;
            document.getElementById('ws-section').style.display = 'block';
            document.getElementById('current-user-id').innerText = currentUserId;
            connectWebSocket(currentUserId);
        }

    } catch (error) {
        resultDiv.innerText = "错误: " + error.message;
    }
}
