# 溯文 · TraceWrite

武汉大学《开源软件与技术》课程 2026 · 选题二  
作者　周佳俊

溯文把原始资料、阅读摘录和文稿中的引用连在一起。每处引用绑定使用当时的语料版本。作者可以从句末编号追到原文，也可以从一条已修订的材料找到所有受影响的文档。项目在本机运行，提供 Markdown、DOCX 和 LaTeX 导出。AI 为可选功能。

![溯文编辑器中的大纲、正文和引用详情](docs/suwen-figures/fig-07.png)

## 下载后启动

从仓库下载 ZIP 后**完整解压**，或克隆项目。找到同时包含 `start-linux.sh`、`run.py`、`server`、`web` 和 `offline` 的目录。以下命令均从该目录运行，目录名称和所在盘符不限。

### Windows 上通过 WSL 2 运行

使用 Ubuntu 22.04 LTS 的 x86_64 版本和系统自带的 CPython 3.10。首次安装 WSL 或 Ubuntu 需要联网。已安装的读者可以跳过安装。

1. 在 PowerShell 中执行 `wsl.exe --list --verbose`。若没有 Ubuntu 22.04，请在管理员 PowerShell 中执行 `wsl.exe --install -d Ubuntu-22.04`，按提示重启并初始化 Linux 用户。参见 [Microsoft 安装说明](https://learn.microsoft.com/zh-cn/windows/wsl/install)。
2. 在 Windows 文件资源管理器中打开上述仓库根目录。在地址栏输入 `powershell` 并按回车，依次执行下列命令。第一行应显示 `True`。若列表中实际名称是 `Ubuntu`，将命令里的 `Ubuntu-22.04` 换成实际名称。

```powershell
Test-Path -LiteralPath .\start-linux.sh
wsl.exe -d Ubuntu-22.04 --exec bash ./start-linux.sh
```

3. 保持窗口打开。看到 `Application startup complete` 后访问 [溯文工作台](http://127.0.0.1:8765/)。在另一个 PowerShell 可执行 `Start-Process 'http://127.0.0.1:8765/'`。
4. 停止前先保存文档，在运行服务的窗口按 Ctrl+C。下次再次运行第二行即可。

### 已在 Linux 终端

```bash
bash ./start-linux.sh
```

Ubuntu 22.04 x86_64、CPython 3.10 环境下，启动器使用 `offline/` 中的带 SHA-256 校验的 Python wheel 和 `web/dist/` 中的网页。无需全局 pip、Node.js、数据库服务或 API 密钥。用户的虚拟环境按项目路径保存在 `~/.cache/tracewrite/` 中。移动目录后会重新创建环境。

其他平台使用 Python 3.10 以上版本（含 3.10，建议 3.10–3.13），首次运行需联网安装 `requirements.txt`。若缺少 Python 或 venv，在 Ubuntu 中执行 `sudo apt update` 和 `sudo apt install -y python3 python3-venv`。ARM 架构和其他发行版未纳入本次离线验证。

### Windows 原生运行

安装 64 位 Python 并加入 PATH。双击 `启动溯文.cmd`，或从根目录执行 `python -X utf8 run.py`。Windows 首次需联网，虚拟环境位于 `.venv-windows/`。同一份下载目录的两种启动方式默认访问同一个数据库，请勿同时运行。

## 第一次打开

下载后完整解压，按上方命令首次启动，程序会从 [课堂工作区](examples/workspace/README.md) 初始化本机数据库。无需导入文件或配置 AI。首次需要校验并写入原件，请等到终端显示 `Application startup complete` 再打开网页。

本版保存了 2026 年 12 月 18 日的课堂工作区。新用户可看到 **6 个语料库、53 条语料、16 篇文档、29 份原件**，以及网页内置模板和 1 套个人模板。还保留了 55 个语料版本、17 份文档历史、引用定位、研读笔记、标签和语料收藏。未包含回收站中的已删除文档、浏览器草稿、浏览器偏好和 API 密钥。

### 直接查看已有作品

- 打开[时空序列预测综述](http://127.0.0.1:8765/#editor/16)，点击正文中的引用编号，再从引用详情回到原文。还可打开[时空预测三段话介绍](http://127.0.0.1:8765/#editor/17)或浏览[时空预测库](http://127.0.0.1:8765/#library/6)的 20 条语料。
- 在[模板中心](http://127.0.0.1:8765/#templates)的“我的模板”查看“研发投入年度对比简报”。选择模板后可以修改和复用。
- 打开[两年对比简报](http://127.0.0.1:8765/#editor/8)和[六年摘录归档](http://127.0.0.1:8765/#editor/9)，对照相同摘录在不同文档里使用的版本。

这些链接适用于默认端口 8765。每位下载者使用自己的本地副本，重启和更新代码都不会把已有数据库重置为课堂数据。修改作者或下载者的本地文档，不会同步给其他人。

### 以前已经运行过旧版

如想保留旧数据并查看新版内容，最简单的做法是把新版 ZIP 解压到另一个目录，从新目录启动。也可以在仓库根目录用下列命令指定新的数据库和端口，无需删除旧库。

```powershell
wsl.exe -d Ubuntu-22.04 --exec env TRACE_DB=data/classroom.db bash ./start-linux.sh --port 18765
```

在浏览器访问 [新版课堂工作区](http://127.0.0.1:18765/)，再次使用同一命令可继续编辑。

### 按操作手册练习

1. 在“我的文档”搜索“研发”，打开《2024与2025年全国研发投入对比》。点第 2 条来源，核对 2025 年全国研发经费及第 2 版出处。
2. 在“引用溯源”搜索“2025年全国总量”。同一条材料在六年摘录归档中仍指向第 1 版。打开一处记录并回到原文，查看文件和选区。
3. 从“语料库”勾选两条材料，点“选材成稿”，选模板并直接创建文档。编辑后保存、预览，再导出 DOCX。在 WPS 中按 Ctrl 点击编号验证跳转。

数据卡整理自年度公报，完整链接见 [六年数据与来源](examples/六年数据与来源.csv)。`examples/` 还提供趋势图、成品简报和时空预测 BibTeX、RIS 题录。手册截图拍摄于整理材料的不同阶段，实际列表可能多出后来保存的文章。

### 仓库维护者注意事项

请使用 Git 或 GitHub Desktop 提交整个目录，保留 `examples/workspace/records.json`、`examples/workspace/files/`、`web/dist/`、`offline/` 和 `.gitattributes`。工作区原件按文件保存，不需要上传 `data/` 中的运行数据库。课堂数据包含论文原件、研读笔记、已保存的测试文稿和文档历史。**公开发布前请核对论文的再分发授权和希望公开的内容**。项目的 MIT 许可不涵盖第三方论文，见[原件来源](examples/workspace/README.md)。

## 手册和实验报告

| 文件 | 适用场景 |
| --- | --- |
| [WSL 命令行启动指南](docs/WSL命令行启动指南.docx) | 下载、首次安装、启动、端口检查及常见故障 |
| [操作手册](docs/操作手册.docx) | 使用随附数据完成阅读、摘录、写作、引用回查与导出 |
| [实验报告 Word 版](docs/实验报告.docx) · [Markdown 版](docs/实验报告.md) | 选题、架构、功能与实验结果，Markdown 需保留相邻的 suwen-figures 文件夹 |
| [功能说明](docs/功能说明.md) · [同类产品对比](docs/同类产品对比.md) | 章节引用规则、数据审核、图表归纳和设计取舍 |

实验报告第 2 章记录原实验机的配置。**下载版以本页和启动指南为准，默认端口为 8765。**

## 可选的 AI 配置

模型通过阿里云百炼的 OpenAI 兼容接口提供。默认的本地流程无需密钥。体验共享演示账号时，向项目维护者私下获取对应的接口地址和密钥，先停止原服务，再运行以下命令。密钥在终端隐藏输入，仅传给本次启动的服务。

```powershell
wsl.exe -d Ubuntu-22.04 --exec bash ./start-linux.sh --ai
```

Linux 在根目录执行 `bash ./start-linux.sh --ai`。Windows 可执行 `python -X utf8 run.py --ai`。业务空间密钥要与签发它的完整兼容地址配套，路径结尾为 `/compatible-mode/v1`。公共服务可按提示留空地址。

如需本机长期使用，将 [ai.example.json](ai.example.json) 复制成 `data/ai.local.json`，只在副本填写 `base_url` 与 `api_key`。该文件是明文，限制为本人读取。也可以同时设置进程环境变量 `TRACE_AI_BASE` 和 `TRACE_AI_KEY`。优先级从高到低依次为 `--ai`、环境变量和本机文件。请勿上传密钥或把它填入示例文件。

在“系统设置”中选择账号已授权的模型并测试连接。发送问题、摘录和前文前应检查确认框，外部请求可能计费。建议为演示使用独立的限额密钥，演示结束后停用。

## 数据与故障排查

- **数据位置**　`data/tracewrite.db` 在第一次启动时创建。停止服务后再备份整个数据库。正式文档与原件随数据库保存，浏览器中的 AI 草稿需要先创建成文档。
- **从空库练习**　在 Ubuntu 的仓库根目录使用 `TRACE_DB=data/practice.db TRACE_SEED=0 bash ./start-linux.sh`。选用一个未存在的数据库文件。以后使用相同命令可继续编辑。
- **端口占用**　在启动命令末尾加 `--port 18765`，访问 [备用地址](http://127.0.0.1:18765/)。若已有旧版占用 8765，务必使用新服务实际监听的端口。
- **无法打开**　检查当前目录和发行版名称。启动成功后，浏览器打开 [工作区接口](http://127.0.0.1:8765/api/state) 应能看到 JSON。仅在本机访问，该应用没有多人身份隔离。
- **缺少前端文件**　完整下载应保留 `web/dist/` 和 `offline/`。若自行更改网页，请按下方命令重建。字体、图片和页面效果以接收端应用实际显示为准。

## 开发与测试

前端使用 Vue 3、TypeScript、Vite、Tiptap 和 PDF.js，后端使用 FastAPI、SQLAlchemy、SQLite 及 python-docx。核心目录包括 `server/`、`tests/`、`web/src/` 和 `web/tests/`。

从仓库根目录运行后端测试。用例使用临时数据库，不调用付费接口。

```bash
bash ./start-linux.sh --test
```

WSL 用户在 PowerShell 执行 `wsl.exe -d Ubuntu-22.04 --exec bash ./start-linux.sh --test`。若需从源码构建前端，请使用 Node.js 22.12+ 和 npm，在同一系统环境中按顺序执行以下命令。

```bash
cd web
npm ci
npm test
npm run build
cd ..
```

前端开发时另开终端，在 web 目录运行 `npm run dev`，默认把 /api 请求转发到 8765。正式启动只需运行主脚本。API 说明见本机 [FastAPI 文档](http://127.0.0.1:8765/docs)。

## 许可与署名

本项目原创软件以 [MIT License](LICENSE) 发布。依赖、字体与外部资料保留各自许可和署名，参见 [第三方声明](THIRD_PARTY_NOTICES.txt) 和 [离线依赖说明](offline/README.md)。提交前请保留 LICENSE、第三方声明和各组件的许可文件。
