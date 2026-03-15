"""
Vercel 部署入口：将 FastAPI 应用暴露给 Vercel 的 Python 运行时。
部署后请在 Vercel 项目设置中配置环境变量：DEEPSEEK_API_KEY 等（参见 .env.example）。
"""
from backend.api import app
