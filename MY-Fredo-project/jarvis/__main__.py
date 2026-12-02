from __future__ import annotations

import uvicorn

from jarvis.kernel.config import get_config


def main() -> None:
    config = get_config()
    uvicorn.run(
        "jarvis.transport.server:app",
        host=config.host,
        port=config.port,
        log_level=config.log_level,
        reload=True,
        reload_dirs=["jarvis"],
    )


if __name__ == "__main__":
    main()
