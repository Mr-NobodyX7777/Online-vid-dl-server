import os
import uvicorn
from .config import ensure_config, settings

if __name__ == "__main__":
    ensure_config()
    uvicorn.run("app.main:app", host=settings.api_host, port=settings.api_port, reload=False)
