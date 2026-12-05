# 2885 【S4-FIN-017】会员空间平台 · 共享空间超额服务费转应收的事件消费

- category=backend / difficulty=medium / reference_price=11000 分（escrow=funded）
- 状态=in_progress / 截止 assignment_deadline=2026-12-08T04:05:20.145653 / 平台 deadline=2026-12-21T15:59:59
- 交付渠道=platform_only / repo_visibility=public / repo_access=none
- latest_delivery_version=0 / rework 0/3

## 需求原文

【项目背景】客户是一家商务会员空间（约 100 家会员企业），正在从「场地运营方」升级为「产业资源连接平台」（下称「会员空间平台」）：会员数据中台与 CRM、知识库与 SOP 工作台、资源对接与商机流转、招商业务员工作台、微信小程序会员端、官网、管理驾驶舱，以及一组 AI 辅助工具。系统私有化部署在客户自有云账号，数据主权归客户。第一期共 30 周、6 个阶段，拆成 1500 个独立工单，本单是其中之一，由核心团队统一验收、集成。
【统一技术约定】后端 Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（pgvector）/ Redis；工作台前端 React + TypeScript + TDesign；小程序为微信原生 + TypeScript + TDesign 小程序组件。业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、updated_at、deleted_at（软删除）；金额一律以「分」存整数；配置与密钥只从环境变量读取；不得引入向境外发送数据的第三方 SDK；依赖其他工单的接口时，用接口桩或 mock 先行，并在 README 写明对接点。
【数据与保密】只用虚构的测试数据，不得使用任何真实个人信息或企业信息；交付物中不出现客户名称；本单信息仅用于完成本单。
【交付方式】代码：GitHub 仓库或 PR 链接（私有仓库请邀请审核），附 README（运行与测试方法）和测试结果；设计：Figma 链接或源文件；文档：Markdown、Word 或 PDF。
【所属阶段】Stage iv 联调、试运行与上线 · 模块：回款与开票对接
【本单范围】会议室、洽谈室、多功能厅、录音间按次预订，会籍权益自动抵扣，超出部分产生服务费，金额由空间预订侧按规则计算并月结确认。本单只负责把已确认的超额账单转成应收：消费 booking.overage_confirmed 事件（企业、月份、明细：空间、时段、计费时长、单价（分）、金额（分）），生成 fee_type=service_fee 的分期，挂在该企业当前有效合同的计划下；没有有效合同时生成 source=ad_hoc 的独立计划。到期日默认次月 10 日（可配置）；明细存 item_details，供开票明细与合同标签页展示；同一企业同一月份只生成一次。本模块不重算金额，只校验明细金额之和等于账单总额，不等时拒收并告警。
【交付物】事件消费者、事件样例与 JSON Schema、测试、README（事件格式与对接点）
【依赖】S2-SPACE（空间与租约）（可先用接口桩或 mock）

## 验收标准（平台原文）

1. 投递含 3 条明细的事件，生成 1 条服务费分期，金额等于明细之和
2. 同一企业同一月份重复投递不重复生成
3. 无有效合同的企业生成 source=ad_hoc 的独立计划
4. 明细之和与总额不一致的事件被拒收，并产生 1 条告警日志

## 验收示例



## 工具与提示

[object Object]
