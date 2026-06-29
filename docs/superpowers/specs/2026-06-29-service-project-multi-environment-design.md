# 服务与项目多环境管理设计

## 背景

当前服务模型把运行配置直接挂在服务上，包括 agent、容器名、端口、环境变量、挂载卷、网络、资源限制和重启策略。这个模型只能表达一个运行实例，无法同时管理 `dev`、`prod` 等环境。

本设计重塑项目、服务、发布和运行模型，支持项目级环境管理。当前系统仍处于开发阶段，因此实现时不需要兼容旧数据或旧 API，可以直接调整表结构、领域模型和前端交互。

## 目标

- 项目可以管理多个环境，例如 `dev`、`prod`。
- 每个项目必须有且只有一个默认环境。
- 每个服务必须拥有项目默认环境配置。
- 服务只能启用项目中已有的环境；非默认环境按服务按需启用。
- 构建保持服务级，不区分环境。
- 发布必须选择环境。
- 运行状态、日志、资源监控和容器操作必须按环境执行。
- 网络名和容器名由后端生成，并包含项目和环境信息，避免不同环境冲突。
- 前端尽量只暴露用户关心的逻辑名，隐藏 Docker 真实命名细节。

## 非目标

- 不做旧数据迁移和旧 API 兼容。
- 不实现自动发布规则、灰度发布、审批流或定时发布。
- 不实现环境配置 diff 或复杂继承 UI。
- 不在第一版自动清理远端 Docker 容器或网络；删除被使用环境时先禁止删除。

## 核心模型

### 项目环境

新增 `project_environments`：

- `id`
- `project_id`
- `name`：环境唯一名称，例如 `dev`、`prod`
- `is_default`
- `created_at`
- `updated_at`

约束：

- 同一项目下 `name` 唯一。
- 同一项目必须且只能有一个默认环境。
- 默认环境不可删除。
- 环境名建议限制为小写字母、数字、短横线。
- 环境名作为 URL、发布记录和服务环境配置中的稳定标识，第一版不支持重命名；需要调整名称时创建新环境并迁移服务配置。
- 前端直接展示环境 `name`，不维护额外展示名。

创建项目时自动创建默认环境 `dev`。

### 项目 slug

项目新增不可变 `slug`，用于生成 Docker 侧真实资源名。项目显示名允许修改，但 `slug` 不随显示名变化，避免历史容器名和网络名漂移。

### 服务通用配置

`services` 只保留所有环境共享的配置：

- 服务名
- 项目 ID
- 镜像仓库
- 构建配置：是否启用构建、构建 agent、Git 仓库、默认分支、Dockerfile 路径、构建目录、多平台构建、构建超时
- 健康检查配置：端口、路径、超时、间隔、重试次数
- 创建时间和更新时间

从 `services` 移除环境专属运行字段：

- `default_agent_id`
- `container_name`
- `ports`
- `env`
- `volumes`
- `network_ids`
- `memory_limit_mb`
- `cpu_limit`
- `restart_policy`

### 服务环境配置

新增 `service_environments`：

- `id`
- `project_id`
- `service_id`
- `environment_name`
- `agent_id`
- `container_base_name`
- `container_name`
- `ports`
- `env`
- `volumes`
- `network_ids`
- `memory_limit_mb`
- `cpu_limit`
- `restart_policy`
- `enabled`
- `created_at`
- `updated_at`

约束：

- 同一服务同一 `environment_name` 唯一。
- `environment_name` 必须属于服务所在项目。
- 默认环境对应记录必须存在且不能禁用或删除。
- 非默认环境按服务启用；启用时默认从当前默认环境配置复制一份。

### 项目网络

网络使用“用户逻辑名 + 后端真实名”的模型。

前端用户只填写逻辑名，例如 `backend`。后端按环境生成并存储 Docker 真实网络名，例如：

- `demo_dev_backend`
- `demo_prod_backend`

建议将 `project_networks` 改为环境感知：

- `id`
- `project_id`
- `environment_name`
- `name`：用户逻辑名
- `docker_name`：后端生成的真实 Docker 网络名
- `driver`
- `created_at`
- `updated_at`

约束：

- 同一项目、同一环境下 `name` 唯一。
- 同一项目、同一环境下 `docker_name` 唯一。
- 新增项目环境时，为已有逻辑网络生成该环境下的网络记录。
- 新增逻辑网络时，为项目所有环境生成对应网络记录。

服务环境配置选择网络时保存当前环境下的网络 ID；发布 runner 使用该网络记录的 `docker_name`。

### 发布记录

`deployments` 增加 `environment_name`。

发布记录保存发布时的运行快照：

- `environment_name`
- `target_agent_id`
- `container_name`
- `image_tag`
- `resolved_image`

发布历史仍按服务汇总展示，但每条记录必须显示环境标签，并支持按环境过滤。

### 构建记录

构建保持服务级，不增加环境字段。构建只产出镜像 tag；发布时再选择环境和镜像 tag。

## 命名规则

Docker 侧真实资源名统一由后端生成。

- 容器名：`{project_slug}_{environment_name}_{container_base_name}`
- 网络名：`{project_slug}_{environment_name}_{network_name}`

后端需要提供集中命名函数，供服务环境保存、网络保存和发布 runner 使用。前端可以展示真实名预览，但不允许用户直接编辑真实名。

## 默认环境规则

- 创建项目时自动创建默认环境 `dev`。
- 创建服务时自动创建默认环境的 `service_environments`。
- 设置默认环境时，目标环境必须存在。
- 切换默认环境时，如果某些服务没有目标环境配置，后端自动从旧默认环境配置复制一份。
- 旧默认环境切换后变成普通环境，可以按服务停用，但不能影响已有发布记录。

## API 设计

### 项目环境

- `GET /api/projects/{project_id}/environments`
- `POST /api/projects/{project_id}/environments`
- `PUT /api/projects/{project_id}/environments/{name}`
- `POST /api/projects/{project_id}/environments/{name}/set-default`
- `DELETE /api/projects/{project_id}/environments/{name}`

### 服务

- `GET /api/projects/{project_id}/services/{service_id}`
  - 返回服务通用配置、项目环境列表、服务已启用环境配置。
- `PUT /api/projects/{project_id}/services/{service_id}`
  - 只更新服务通用配置。
- `POST /api/projects/{project_id}/services/{service_id}/environments/{name}/enable`
- `PUT /api/projects/{project_id}/services/{service_id}/environments/{name}`
- `DELETE /api/projects/{project_id}/services/{service_id}/environments/{name}`

服务环境运行接口使用 `env` query 参数：

- `GET /api/projects/{project_id}/services/{service_id}/container?env=prod`
- `GET /api/projects/{project_id}/services/{service_id}/container/logs?env=prod`
- `GET /api/projects/{project_id}/services/{service_id}/container/resources/history?env=prod`
- `POST /api/projects/{project_id}/services/{service_id}/container/start?env=prod`
- `POST /api/projects/{project_id}/services/{service_id}/container/stop?env=prod`
- `POST /api/projects/{project_id}/services/{service_id}/container/restart?env=prod`
- `POST /api/projects/{project_id}/services/{service_id}/container/delete?env=prod`

运行接口如果未传 `env`，后端使用项目默认环境。

### 发布

- `POST /api/projects/{project_id}/services/{service_id}/deployments`
  - body: `{ "environment_name": "prod", "image_tag": "v1.2.3" }`
- `GET /api/projects/{project_id}/services/{service_id}/deployments?env=prod`

发布 API 必须显式传 `environment_name`。如果环境不存在返回 404；如果服务未启用该环境返回 422。

### 构建

构建接口保持服务级，不增加环境参数。

## 服务详情页设计

服务详情页保留五个 tab：

1. 概览
2. 发布
3. 构建
4. 运行情况
5. 配置

### 概览

概览不区分环境。

- 基础信息卡片保留服务名、镜像仓库、构建是否启用、默认环境等。
- 去掉镜像标签和分支。
- 删除运行配置卡片。
- 保留最近构建卡片。
- 新增最近发布卡片，展示环境、镜像 tag、状态、时间。
- 新增所有启用环境的运行概览，包括容器状态、镜像 tag、端口、agent 和快捷入口。

### 发布

发布 tab 不按单一环境切换，但所有发布操作必须选择环境。

- 发布历史默认显示全部环境。
- 支持按环境筛选。
- 手动发布必须选择环境，默认选项目默认环境。
- 回滚放在发布 tab：选择环境，再选择历史成功发布的镜像 tag 重新发布。
- 发布规则第一版只保留入口或基础占位，不实现复杂自动化。

### 构建

构建不区分环境。

- 查看构建历史。
- 手动触发构建。
- 设置构建规则。
- 构建产物作为所有环境共享的候选镜像。

### 运行情况

运行情况区分环境。tab 内显示环境选择器，URL 使用 `?tab=runtime&env=prod`。

内容整合：

- 容器详情
- 当前镜像
- 端口
- 日志
- 资源监控
- 启动、停止、重启、删除容器

所有容器操作都必须解析到明确环境。显式传 `env` 时使用指定环境，未传时使用项目默认环境。

### 配置

配置 tab 内按环境切换，并拆成通用配置和环境配置。

通用配置：

- 基础信息
- 镜像仓库
- 构建配置
- 健康检查

环境配置：

- agent
- 基础容器名
- 真实容器名预览
- 端口
- 环境变量
- 挂载卷
- 网络
- 资源限制
- 重启策略

默认环境配置不可删除；非默认环境可以启用、编辑、停用或删除配置。

## 项目详情页设计

项目详情页增加环境管理。

环境管理：

- 查看环境列表。
- 创建环境。
- 设置默认环境。
- 删除非默认且未被使用的环境。

网络管理：

- 用户只输入逻辑网络名，例如 `backend`。
- 后端为项目所有环境生成真实 Docker 网络名。
- 列表展示逻辑网络名，并可展开查看各环境真实 Docker 网络名。

## 发布与运行流程

发布流程：

1. 用户选择环境和镜像 tag。
2. 后端校验项目、服务、环境、服务环境配置。
3. 后端从服务环境配置读取 agent、容器名、端口、环境变量、挂载卷、网络、资源限制、重启策略。
4. 后端解析镜像仓库和 tag，创建 deployment 记录。
5. runner 拉取镜像。
6. runner 确保当前环境网络存在。
7. runner 停止并删除当前环境旧容器。
8. runner 使用环境配置启动新容器。
9. runner 执行通用健康检查。
10. runner 写入发布结果。

运行状态、日志、资源历史和容器操作都通过 `?env=xxx` 定位到服务环境配置，并使用该配置的 `agent_id` 和 `container_name`。

## 实施拆分

### 第一阶段：数据模型与服务层

- 重建服务相关表。
- 增加项目 `slug`。
- 增加项目环境表。
- 服务表只保留通用配置。
- 增加服务环境表。
- 网络表改为环境感知。
- 发布表增加 `environment_name`。
- 后端集中提供容器名和网络名生成函数。

### 第二阶段：API 与运行发布逻辑

- 实现项目环境 CRUD。
- 实现服务通用配置更新。
- 实现服务环境启用、更新、删除。
- 运行 API 支持 `?env=xxx`。
- 发布 API 必须带 `environment_name`。
- Docker 发布 runner 使用服务环境配置运行容器、确保环境网络。

### 第三阶段：前端数据模型与服务创建

- 更新 TypeScript 类型和 API client。
- 服务创建流程拆分通用配置和默认环境配置。
- 创建服务时自动带默认环境配置。
- Compose 解析先解析为默认环境配置。

### 第四阶段：服务详情页重构

- tab 调整为概览、发布、构建、运行情况、配置。
- 概览增加所有启用环境运行概览。
- 发布记录显示并筛选环境。
- 发布弹窗必须选择环境。
- 构建保持不区分环境。
- 运行情况合并日志、资源监控、容器详情和操作按钮。
- 配置页拆分通用配置和环境配置。

### 第五阶段：项目环境与网络管理

- 项目详情页增加环境管理。
- 项目网络管理只让用户输入逻辑名。
- 新增环境时同步生成已有逻辑网络。
- 新增逻辑网络时同步生成所有环境下网络。

## 测试策略

后端测试：

- 创建项目自动生成 `dev` 默认环境。
- 环境名项目内唯一。
- 默认环境不可删除。
- 创建服务自动生成默认环境配置。
- 非默认环境按需启用，并从默认环境复制配置。
- 发布必须带环境。
- 发布到未启用环境返回 422。
- 运行 API 未传 `env` 使用默认环境。
- 容器名和网络名生成稳定。
- 构建接口不要求环境。

前端测试：

- 服务详情 tab 路由保留 `tab` 和 `env` query。
- 运行情况和配置 tab 能切换环境。
- 发布弹窗必须选择环境。
- 构建 tab 不显示环境选择。
- 概览展示所有启用环境运行状态。

## 风险与约束

- 项目 slug 一旦生成不应修改，否则 Docker 资源名会变化。
- 切换默认环境会自动补齐服务环境配置，需要保证复制逻辑可预期。
- 删除环境第一版应保守处理，避免留下不可见的远端容器和网络。
- 网络表改为环境感知后，服务环境配置必须只引用同一环境下的网络。
- 发布历史需要保存当时的容器名和环境名，避免后续配置修改影响历史记录。
