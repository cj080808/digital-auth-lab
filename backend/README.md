# Backend

FastAPI implementation of the REST and WebSocket API described in the repository README.

## Run locally

Use Python 3.9 or newer:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --only-binary greenlet
$env:COOKIE_SECURE = "false"
$env:JWT_SECRET_KEY = "replace-with-a-long-random-secret"
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`; OpenAPI docs are at `/docs`.
Set `DATABASE_URL` to select the database. SQLite is used by default. For HTTPS
deployment, configure a trusted TLS certificate at the reverse proxy and keep
`COOKIE_SECURE=true` (the default). Set a stable, private `JWT_SECRET_KEY` in
every deployed environment; without it, a process-random key is used and tokens
will not remain valid after restart.

## Tests

pip install pytest -i https://pypi.tuna.tsinghua.edu.cn/simple

```powershell
python -m pytest
```

## Local client certificates

The certificate page issues an RSA client certificate for the signed-in account
and downloads it as a password-protected PKCS#12 file. Each issuance creates a
new key pair. The service stores issuance metadata and reports the status of
the latest certificate. The uploaded export password and client private key are
used in memory. Use localhost or HTTPS for enrollment because the export
password travels with the request.

The backend creates its local CA on the first certificate export or root
download. Keep the backend's `.local-ca` directory private to the service
account and back it up separately. Set `CHAT_CA_DIR` to select another private
directory. Its PEM file contains the unencrypted CA signing key. The root
download contains only the public certificate.

## Hotspot enrollment and mutual TLS

Keep FastAPI on 127.0.0.1:8000. From frontend, start Vite with
`node node_modules/vite/bin/vite.js` for local enrollment on 127.0.0.1:5173.
Register or authenticate there, download the personal PKCS#12 file and public
CA root, and sign out before enrolling the next account. Import the personal
file on its owner's device and trust the project's public root for this demo.

From backend, start the protected chat listener with
`.\.venv-run\Scripts\python.exe -m app.start_chat 10.211.83.80`, substituting the
current hotspot IPv4 address. For first-time Wi-Fi enrollment, transfer the
public root from `frontend/public/ca_root.pem` to the device over a trusted
channel and trust it. Visit `https://<hotspot-IP>:8444` to register, log in
and download the device certificate. Import the PKCS#12 file, then enter chat.
The launcher builds the frontend and issues a
server certificate for that IP. Open https://10.211.83.80:8443 on the enrolled
device. The listener requires a client certificate and forwards its verified
serial to the loopback backend for login, API and WebSocket identity checks.
Each new issuance replaces the account's previously accepted serial.

## 管理员挂失与恢复

在运行服务的电脑上，从 backend 目录执行命令，使用与服务相同的 DATABASE_URL 和 CHAT_CA_DIR。管理员先通过独立渠道核验账号所有者身份。下例中的 alice 是待处理的账号。

```powershell
.\.venv-run\Scripts\python.exe -m app.manage_certificate revoke alice
.\.venv-run\Scripts\python.exe -m app.manage_certificate recover alice --output alice-recovered.p12
```

恢复命令交互读取导入密码，仅写入新文件。将加密证书包交给本人，密码另行交付。账号首次领证后，8444 的密码登录不再具有换证权限。正常换证使用当前证书登录 8443，在「证书管理」中签发。挂失或换证由应用按序列号拒绝旧证书；空闲聊天连接每 5 秒复查，收发时也复查。当前实现采用应用层挂失，未配置 TLS 层的 CRL 或 OCSP。

启动器输出 CA 证书的 SHA-256 指纹，可通过独立渠道与用户核对。请保护 .local-ca 的操作系统访问权限，其中的 authority.pem 含未加密 CA 私钥；仅分发 frontend/public/ca_root.pem。

## PKI 实验验收

先构建 frontend，在 backend 目录使用项目虚拟环境执行：

```powershell
$env:CHAT_TEST_TLS = "1"
.\.venv-run\Scripts\python.exe -m pytest -q -s
```

协议测试使用临时 CA、数据库、端口和两个独立 TLS 客户端。覆盖受信服务器、服务器不受信、无客户端证书、外部 CA 客户端证书、证书与账号不符、双端 WSS 收发、刷新查询历史、密码补办被拒、换证和挂失断线，以及管理员恢复后的登录。输出包含协商的 TLS 版本和密码套件。课程展示时，两台真实设备再分别导入证书，记录浏览器握手结果和收发画面。

### 网页证书恢复审批

首次注册直接领证；持有有效证书时，从 8443 的「证书管理」自助换证。丢证或过期时，在 8444 登录，进入「丢证恢复」，提交原因并记下申请编号。提交申请不会使旧证书失效。

首个管理员先注册领证。服务器负责人从 backend 目录运行以下命令，将指定的已有账号设为证书管理员；将示例用户名替换为实际用户名：

```powershell
.\.venv-run\Scripts\python.exe -m app.manage_certificate grant-admin 用户名
```

管理员用自己的证书和账号密码登录 8443，进入「证书管理台」。管理台提供用户目录、申请与处理记录。管理员独立核验身份、填写核验说明后批准，系统挂失旧证书并向管理员显示十分钟领取码。管理员将码单独交给本人。相同账号不能审批自己的申请；唯一管理员丢证时使用本机恢复命令。撤销管理员资格使用 remove-admin。

申请页和管理台打开时每十秒刷新。用户在 8444 输入领取码并设置导入密码，下载新 .p12。领取码只授权一次签发，首次领取后十分钟内可以用同一码重试下载同一份加密文件。导入时使用首次领取设置的密码。过期未领取的审批需重新申请。
