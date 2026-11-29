# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 栖息证据与评价报告

栖息地图层有独立的版本与发布口径，报告只保存图层证据快照：

- 图层字段新增 `版本`、`系列编号`、`发布时间`、`现行版本`。同一海域同名图层属于同一系列，
  同名但跨海域（例如黄海与东海都叫「黄海珊瑚栖息地」）属于不同系列，选材时做归属对照。
- `GET /api/habitat_map/selectable?sea=黄海&substrate=珊瑚礁&report_id=1` 按海域与底质**并用**筛选，
  返回候选、版本分组、跨区域同名图层与提示。草稿/待更新标 `仅预览`，只有已发布且带发布时间的
  图层标 `正式可入报告`。
- `GET /api/habitat_map/{id}/preview` 预览草稿或待更新内容；`POST /api/habitat_map/{id}/revision`
  更新底质等内容，不影响已审定报告里的快照。
- `POST /api/assessment_report/{id}/habitat-evidence` 为报告选用证据，`DELETE` 同路径加
  `/{layer_id}` 移除。海域不符、未发布或报告已审定/已发布时会被拒绝。
- `GET /api/assessment_report/{id}/review-check` 给出当前选材能否继续审定、缺什么、审定实际使用
  哪一份图层；`GET /api/assessment_report/{id}/detail` 回查原图层版本、覆盖海域与审定快照。
- 审定通过时若缺少可信的正式图层证据，报告会被留回 `编写中`，接口返回 `ok=false` 和具体阻塞项，
  报告员可以继续补证。已审定/已发布的报告需先执行 `重新打开` 才能换证据或再次审定。
- 报告详情里的 `审定图层`/`审定快照` 是选定当时的副本，之后发布 V2 或更新底质只会在回查提示中
  体现差异，不会改写报告此前的结论。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`，用于承载各模块业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`；
  需要业务门禁的动作可以返回 `ok=false` 并附带被拦截后仍存在的 `entry`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
