# 部署与知识库配置

以下说明针对独立工作库。三端预览和测试环境的启动步骤见 [README](README.md)。

## 本机入口

在 AutoService 目录运行 .\start.ps1，保持服务窗口开启。在另一个 PowerShell 窗口运行 .\open.ps1 打开本机已配置的管理员工作台。管理员供首次配置使用，岗位人员使用独立凭据。不要分享带片段的登录链接或命令历史。正式部署应使用企业身份系统或短期凭据。

从源码重新建立 Windows x64 环境需要 Python 3.12、uv、npm、Ollama。按以下顺序执行。npm 包只为本机隔离 PostgreSQL 集群提供二进制。包中不含任何数据库、账号凭据或模型。

```powershell
uv venv --python 3.12
uv pip sync requirements.lock
npm ci --ignore-scripts --no-audit --no-fund
.\db.ps1
.venv\Scripts\python.exe core.py admin local-admin | Set-Content -Encoding ascii .private/local.key
.\start.ps1
```

已存在 .private/local.key 时不要重复执行签发命令，重复签发将撤销该标识的旧凭据。管理员通过 .venv\Scripts\python.exe core.py desk <岗位代号> 生成岗位令牌，desk 可换成 repair、after、review。只给对应员工交付凭据，使用不含个人姓名的岗位代号。访问 http://127.0.0.1:18711/ 登录。令牌仅存哈希，浏览器在标签页内保存会话。签发和数据库迁移需要由受信任的运维人员执行。

已有 PostgreSQL 的部署，设置 DATABASE_URL 指向专用库，配置受控的令牌和模型服务环境，在迁移窗口执行 python core.py，再运行 python -m uvicorn server:api --host 127.0.0.1 --port 18711 --no-access-log。使用外部数据库不要运行 db.ps1。HOSTS 为逗号分隔允许域名。版本表在 schema.sql，当前为第 1 版。不得直接把开发数据库升级覆盖到生产环境。

## 空库启用顺序

1. 管理员在基础资料登记经核验的内部车辆代号、车型、手册版及交付日期。车辆代号必须来自可信业务系统，不接受用姓名、电话或车牌代替。可手动录入已核准的报价和真实资源时段。没有价格时不报价。没有工位时段时不能确认建单。
2. 接待选择已登记车辆，录入脱敏后的自然语言需求，核对抽取与历史。选择工位及可选拖车班次。拖车必须在工位开始前结束。确认后创建预约和工单。仅登记本系统资源，未连接外部派车商。故障分类由服务顾问核准，重复判断为同车、同服务、同分类的在办工单。语义相近的不同分类仍要人工排查。
3. 维修到店激活。保养跳过故障初诊，进入授权。有故障描述时先查询图谱，随后由模型选择历史、追问或检查。信息不全会暂停。初诊、辅助诊断、维修指导、维修自检、技术报告分别通过 phase 映射到工作台。所有反馈必须匹配工单版本及等待实例。人确认检测、排除、授权、作业、复测及最终签认。没有可用证据不得人工伪造引文。专家复核需补齐真实资料再继续。
4. 售后按起止日期及车型分析。按月和万公里段聚合。30 日同车同分类重复完结是返修线索，不能等同于确认返修率。趋势只对相邻月份均出现的故障比较样本占比。只保存以已完结工单为来源的报告。售后提交案例后由不同岗位代号审核，审核后再由发布作业写入索引。案例不能替代手册判据。

## 状态和接口

server.py 实现登录校验、角色权限、工单事务及 API。flow.py 编译 LangGraph 父图和接待、维修、售后三个子图。Python 选择业务入口，LLM 只能选择允许动作，无法直连 SQL。接待使用独立草稿线程，维修按 repair:工单号续跑，分析按报告请求隔离。PostgresSaver 与工单行、审计、资源占用共用数据库事务。失败回滚后用原请求重试，已成功的相同请求返回保存结果。当前事务包含模型调用，同工单长任务会等待，需在目标并发规模下实测。前端每次新操作生成新的请求号，网络中断应先刷新核对。

- GET /api/state 返回授权工作区。GET /api/jobs/{id} 查看工单版本与允许动作。
- POST /api/{action} 使用 Authorization Bearer 与 JSON。每条命令必带 request（UUID），已存在工单操作还需 job、rev，恢复需 wait_id、note。使用最新反馈携带的 source，签认需显式 confirm。参见 ui.js 和 verify.py。
- POST /media/{job}/{kind} 接收去身份化原始图片或音频，最大 10 MB。document 直达 OCR，scene 直达 YOLO，voice 直达 ASR，unknown 经 VLM 分类后分发。识别结果先回填再经技师核对。设置 OCR_URL、YOLO_URL、ASR_URL、VLM_URL 及同前缀 _TOKEN。各服务接收 multipart 文件 file。OCR/ASR 返回 text，VLM 返回 category（document、scene 或 other）及 text，YOLO 返回 model=yolov8s、detections 数组，每项 label、confidence。仅允许授权的内网服务。未交付模型训练数据和权重。

## 知识库联调

OLLAMA 默认 http://127.0.0.1:11439，LLM 默认 qwen2.5:latest，EMBEDDING 默认 bge-m3:latest。本机启动脚本寻找 D:\Ollama。新主机按实际端点配置。未配置外部追踪，禁止将维修记录送往未授权模型。
配置 NEO4J_URI、NEO4J_USER、NEO4J_PASSWORD、MILVUS_URI、MILVUS_TOKEN、COLLECTION、CROSS_ENCODER_URL、RERANK_THRESHOLD。采用独立版本集合。检索服务用只读账号，发布进程单独使用写权限。阈值按当前精排模型和独立标注集校准，不设虚构默认值。reranker.py 在隔离环境安装 sentence-transformers、fastapi、uvicorn，设置 CROSS_ENCODER_PATH 为已审核的本地权重目录，运行 uvicorn reranker:app --host 127.0.0.1 --port 18713，地址以 /rerank 结束。

先执行 python publish.py init，再以 python publish.py manual --file <已脱敏并逐条审核的JSONL> 导入手册。每行必备 source 唯一证据号、document、model、edition、cause、condition、standard、page（字符串）、purpose（diagnosis 或 procedure）、text、aliases（实体别名数组）、editor、reviewer、approved（布尔真）。可选 dependency 指向所需前置 source。输入须受控，审核字段本身不构成电子签名。python publish.py cases 批量处理已双人审核案例。索引采用确定性 ID 重试，跨库没有分布式原子提交，发布前须建立版本隔离、对账和失败恢复机制。

knowledge.py 使用 Milvus BM25 和稠密向量 RRF 融合、Neo4j 别名匹配和有界单跳关系、同源去重、分组 MMR、CrossEncoder、证据门控和一次定向补查。图谱仅在初检及候选全部排除后使用。资料需精确匹配车型和版本。Top-5 的依赖、条件、字段检查不能证明语义正确，技师必须复核。真实检索效果需用已标注的工单单独评估。

## 验收与生产阻断项

正式开放前需要企业侧授权数据、车辆与客户关系核验、业务接口对接、真实工位及拖车资源、经过校准的资料库、视觉与语音服务。当前支持单组织内网岗位使用，缺少企业 SSO、凭据自动过期、跨门店数据隔离、细粒度车主授权、备份恢复演练、容量压测、监控告警、审计防篡改和数据留存清除策略。脱敏正则覆盖有限，原始输入可能进入检查点，禁止提交敏感资料。请在隔离环境完成安全和业务验收后再上线。

