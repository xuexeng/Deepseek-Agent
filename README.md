# Harness Lite · GitHub Pages 部署

一个纯静态的单页应用（只有 `index.html`），不需要 node、不需要构建、不需要后端。
所有会话与密钥都只存在访问者自己浏览器的 localStorage 里。

## 一、部署（3 条命令）

```bash
# 在 GitHub 上先建一个空仓库，比如 harness-lite，然后把这里的文件推上去
cd github-pages
git init
git add -A
git commit -m "Harness Lite: 自密钥 Agent 工作台"
git branch -M main
git remote add origin https://github.com/<你的用户名>/harness-lite.git
git push -u origin main
```

然后：仓库 **Settings → Pages → Build and deployment**
- Source 选 **Deploy from a branch**
- Branch 选 **main**，目录选 **/ (root)**
- 保存，等 1 分钟，访问 `https://<你的用户名>.github.io/harness-lite/`

> `.nojekyll` 已经放好（防止 Jekyll 处理忽略文件）；单文件其实不加也能跑，留着更稳。

## 二、文件说明

| 文件 | 作用 |
|---|---|
| `index.html` | 整个应用：会话栏 + 对话区 + 设置 + Agent 工具循环 + 内置 Ubuntu 22.04 沙箱 |
| `.nojekyll` | 关闭 Jekyll |
| `harness-bridge.py` | 可选：把 Agent 接到真实 Ubuntu 22.04 容器（不用 Pages 也能跑） |

## 三、第一次打开

1. 右上角齿轮 → 填 **API 接口**（默认 `https://api.deepseek.com`）和 **API Key**
2. 点「测试连接」，成功会列出账号可用模型（默认 `deepseek-flash`）
3. 想让它动手：设置里把模式切到 **Agent**

## 四、几个必须知道的边界

- **HTTPS 限制**：GitHub Pages 是 https，接口地址也必须是 https，否则被浏览器当混合内容拦掉。
- **CORS**：DeepSeek 官方接口允许浏览器直连；换别的服务商如果不放行跨域，就会报网络错误（页面上会提示）。
- **密钥不会进仓库**：Key 只写在浏览器 localStorage，推上去的 html 里没有明文 Key。别把 Key 手写进文件再 push。
- **给别人用**：每个访问者用自己的 Key。想做成对外产品，需要加后端把 Key 藏起来。
- **远程容器桥接**：`harness-bridge.py`（父目录）跑在自己机器上时，https 页面请求 `http://127.0.0.1:8787` 一般可用；若浏览器按「私有网络访问」拦截，用内网穿透给桥接服务套一层 https 地址即可。

> （注：部分内容由豆包 AI 生成）