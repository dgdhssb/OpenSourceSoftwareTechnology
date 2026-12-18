# Ubuntu 22.04 离线运行资源

适用于 x86_64、glibc 和 CPython 3.10。下载整个仓库后从项目根目录运行 `bash ./start-linux.sh`。不要单独解压 wheel。

通用的 pip wheel 作为虚拟环境内的安装工具，其哈希保存在 pip.sha256。linux-cp310-x64/requirements.lock 记录依赖版本和 SHA-256。安装器离线模式使用 --no-index、--only-binary 和 --require-hashes。其他平台通过 requirements.txt 在线解析兼容版本。

以下为打包组件和可获取源码的项目页面。原始许可证及版权声明保留在每个 .whl 内的 .dist-info 目录。wheel 可作为 ZIP 查看。项目 MIT 许可仅覆盖项目原创软件。

| 项目 | 版本 | 上游源码与发行包 |
| --- | --- | --- |
| annotated_doc | 0.0.6 | [PyPI](https://pypi.org/project/annotated_doc/0.0.6/#files) |
| annotated_types | 0.8.0 | [PyPI](https://pypi.org/project/annotated_types/0.8.0/#files) |
| anyio | 4.16.0 | [PyPI](https://pypi.org/project/anyio/4.16.0/#files) |
| certifi | 2026.11.20 | [PyPI](https://pypi.org/project/certifi/2026.11.20/#files) |
| click | 8.5.1 | [PyPI](https://pypi.org/project/click/8.5.1/#files) |
| exceptiongroup | 1.3.2 | [PyPI](https://pypi.org/project/exceptiongroup/1.3.2/#files) |
| fastapi | 0.162.5 | [PyPI](https://pypi.org/project/fastapi/0.162.5/#files) |
| greenlet | 3.5.6 | [PyPI](https://pypi.org/project/greenlet/3.5.6/#files) |
| h11 | 0.16.0 | [PyPI](https://pypi.org/project/h11/0.16.0/#files) |
| httpcore | 1.0.9 | [PyPI](https://pypi.org/project/httpcore/1.0.9/#files) |
| httpx | 0.28.1 | [PyPI](https://pypi.org/project/httpx/0.28.1/#files) |
| idna | 3.22 | [PyPI](https://pypi.org/project/idna/3.22/#files) |
| importlib_metadata | 9.0.1 | [PyPI](https://pypi.org/project/importlib_metadata/9.0.1/#files) |
| lxml | 6.2.1 | [PyPI](https://pypi.org/project/lxml/6.2.1/#files) |
| opentelemetry_api | 1.46.1 | [PyPI](https://pypi.org/project/opentelemetry_api/1.46.1/#files) |
| pillow | 12.3.0 | [PyPI](https://pypi.org/project/pillow/12.3.0/#files) |
| pydantic | 2.14.4 | [PyPI](https://pypi.org/project/pydantic/2.14.4/#files) |
| pydantic_core | 2.50.5 | [PyPI](https://pypi.org/project/pydantic_core/2.50.5/#files) |
| python_docx | 1.2.0 | [PyPI](https://pypi.org/project/python_docx/1.2.0/#files) |
| sqlalchemy | 2.0.59 | [PyPI](https://pypi.org/project/sqlalchemy/2.0.59/#files) |
| starlette | 1.7.0 | [PyPI](https://pypi.org/project/starlette/1.7.0/#files) |
| typing_extensions | 4.16.0 | [PyPI](https://pypi.org/project/typing_extensions/4.16.0/#files) |
| typing_inspection | 0.4.5 | [PyPI](https://pypi.org/project/typing_inspection/0.4.5/#files) |
| uvicorn | 0.54.0 | [PyPI](https://pypi.org/project/uvicorn/0.54.0/#files) |
| zipp | 4.1.2 | [PyPI](https://pypi.org/project/zipp/4.1.2/#files) |
| pip | 25.1.1 | [PyPI](https://pypi.org/project/pip/25.1.1/#files) |
