# 璇玑 · 前后端分离

- **后端**：`backend/` — FastAPI，易经起卦 + 流式接口（璇玑输出）
- **前端**：`frontend/` — Streamlit 对话界面，请求后端 API

## 1. 环境与依赖

在项目根目录（本目录）执行，建议使用同一虚拟环境：

```bash
# 创建并激活虚拟环境（若尚未创建）
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 安装后端 + 前端依赖（可一起装）
pip install -r backend/requirements.txt
pip install -r frontend/requirements.txt
```

## 2. 配置 API Key（DeepSeek / OpenAI）

**后端**从**项目根目录**的 `.env` 读 key，前后端共用这一份配置，无需单独给后端再配。

### 若还没配过

1. 在项目根目录（`/Users/laihua/Desktop/files`）新建文件 **`.env`**（没有的话可复制 `.env.example` 再改）  
   ```bash
   cd /Users/laihua/Desktop/files
   cp .env.example .env
   ```

2. 打开 `.env`，填入 DeepSeek 的 key：  
   ```env
   DEEPSEEK_API_KEY=你的_deepseek_api_key
   ```

3. **保存后重启后端**（在后端所在终端 Ctrl+C 停掉，再执行）：  
   ```bash
   .venv/bin/python -m uvicorn backend.api:app --reload
   ```

前端不用改，会继续请求当前后端；占卜时会由后端用 `.env` 里的 key 调 DeepSeek。

### 可选：Dify 知识库（小白向配置）

Dify 是一个「知识库 + AI」平台，这里用它来存易经卦辞、象传、断语资料与心理相关文本，推演时自动检索相关内容让 AI 解读更贴题。**不配置也能正常使用**，只是不会用外部知识库。

#### 第一步：注册并进入 Dify

1. 打开浏览器访问：**https://cloud.dify.ai**（Dify 云）或你公司/自建的 Dify 地址。
2. 注册/登录账号，进入控制台首页。

#### 第二步：创建知识库并拿到 API 密钥

1. 左侧菜单点 **「知识库」**（或 Knowledge / 数据集）。
2. 点 **「创建知识库」**，起个名字（例如「易经断语」），创建完成会进入该知识库。
3. **上传或添加文档**：  
   - 点「添加文档」→ 可上传 TXT、PDF、Word，或选择「通过文本创建」直接粘贴卦辞、象传、断语、心理小知识等。  
   - 保存后等待「索引完成」（页面会显示状态）。
4. **拿 API Key 和知识库 ID**：  
   - 在 Dify 里打开 **「设置」** 或 **「API 访问」**，创建/复制一个 **API 密钥**（形如 `app-xxx`），这就是后面的 `DIFY_API_KEY`。  
   - 知识库 ID：在「知识库」列表里点进你的知识库，浏览器地址栏或页面设置里会看到一长串 **id**（例如 `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`），这就是 `DIFY_DATASET_ID`。  
   - 若找不到 id，可用下面「第三步」里的接口在终端查列表。

#### 第三步：在项目里填好 .env

在项目根目录打开 **`.env`**，增加或修改为（把尖括号换成你真实信息）：

```env
# Dify 知识库（三行都要填）
DIFY_API_KEY=你的_API密钥
DIFY_BASE_URL=https://api.dify.ai/v1
DIFY_DATASET_ID=你的知识库id
```

- **DIFY_BASE_URL**：用 Dify 云就填 `https://api.dify.ai/v1`；自建就填你的 Dify 地址，末尾加 `/v1`。
- **如何查知识库 id**：在终端执行（把 `你的_API密钥` 换成上面复制的 key）：

```bash
curl -s -H "Authorization: Bearer 你的_API密钥" "https://api.dify.ai/v1/datasets?page=1&limit=20"
```

返回的 JSON 里每个知识库都有 `id` 字段，复制你要用的那个填到 `DIFY_DATASET_ID`。

#### 第四步：重启后端

保存 `.env` 后，在后端所在终端按 **Ctrl+C** 停掉，再执行：

```bash
cd /Users/laihua/Desktop/files
.venv/bin/python -m uvicorn backend.api:app --reload
```

之后占卜时会自动用 Dify 知识库做检索；若某次检索失败或未配置，占卜仍会正常进行，只是不会带知识库内容。

## 3. 启动方式

**先启动后端**（在项目根目录）：

```bash
uvicorn backend.api:app --reload
```

浏览器可访问 http://127.0.0.1:8000 查看 API 状态。

**再启动前端**（新开一个终端，项目根目录）：

```bash
streamlit run frontend/app.py
```

浏览器打开 http://localhost:8501 使用对话界面。前端默认请求 `http://127.0.0.1:8000`，可通过环境变量修改：

```bash
export BACKEND_URL=http://127.0.0.1:8000
streamlit run frontend/app.py
```

## 4. 接口说明

| 接口 | 说明 |
|------|------|
| `GET /` | 健康检查 |
| `POST /divination` | 一次性返回完整命理解读（JSON） |
| `POST /divination/stream` | 流式返回命理解读（打字机效果，text/plain） |

> 兼容说明：仍保留旧路径 `POST /tarot`、`POST /tarot/stream`，但内部已不再抽卡，等同于易经起卦解读。

## 5. 部署到 Vercel（仅后端 API）

本项目已包含 Vercel 配置，可将 **FastAPI 后端** 部署为 Vercel Serverless Function，前端 Streamlit 需另行部署（如 [Streamlit Community Cloud](https://share.streamlit.io/)）。

### 步骤

1. **推送代码到 Git**（GitHub / GitLab / Bitbucket），确保根目录包含：
   - `index.py`（Vercel 入口，导出 FastAPI `app`）
   - `vercel.json`
   - `requirements.txt`（根目录，含后端依赖）
   - `backend/` 目录

2. **在 Vercel 创建项目**  
   - 打开 [vercel.com](https://vercel.com) → 登录 → **Add New Project**  
   - 导入你的 Git 仓库，框架预设选 **Other** 或 **FastAPI**（若出现）  
   - 根目录保持为仓库根目录，无需改 Build Command（Vercel 会自动识别 Python 并执行 `pip install -r requirements.txt`）

3. **配置环境变量**  
   在 Vercel 项目 **Settings → Environment Variables** 中添加与 `.env` 对应的变量，例如：
   - `DEEPSEEK_API_KEY`（必填，用于命理推演）
   - 可选：`OPENAI_API_KEY`、`DIFY_API_KEY`、`DIFY_BASE_URL`、`DIFY_DATASET_ID`（参见 `.env.example`）

4. **部署**  
   保存后重新部署（或推送新提交触发自动部署）。部署完成后会得到形如 `https://你的项目.vercel.app` 的地址。

5. **前端连接线上后端**  
   若前端也部署在别处，将前端的 `BACKEND_URL` 设为上述 Vercel 地址（如 `https://你的项目.vercel.app`）即可。

### 说明

- 仅 **后端 API** 部署在 Vercel；Streamlit 前端需单独部署（Vercel 不适合长连接、有状态的 Streamlit 应用）。
- 流式接口 `POST /divination/stream` 在 Vercel 上可用，但受 [Vercel 函数超时与限制](https://vercel.com/docs/functions/limitations) 约束。
- 本地调试可安装 [Vercel CLI](https://vercel.com/docs/cli) 后执行：`vercel dev`。
