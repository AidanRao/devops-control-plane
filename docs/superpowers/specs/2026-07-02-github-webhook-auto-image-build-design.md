# GitHub Webhook 自动镜像构建设计

## 目标

为服务镜像构建增加两个能力：

- 自动生成镜像版本号，格式为 `服务名-构建号-commit`。
- 支持 GitHub repository push webhook 自动触发镜像构建。

构建号以服务为单位从 1 开始递增。系统允许引入 Redis，用 Redis 承担原子构建号分配和 webhook delivery 幂等，PostgreSQL 继续保存构建历史和审计信息。

## 版本号规则

自动构建生成的 image tag 格式为：

```text
<service-slug>-<build-number>-<commit7>
```

示例：

```text
api-1-a1b2c3d
api-2-e4f5a6b
```

规则：

- `service-slug` 使用现有 `slugify_name(service.name)` 生成，避免 Docker tag 非法字符。
- `build-number` 使用 Redis `INCR` 分配，key 为 `image-build:service:{service_id}:counter`。
- `commit7` 使用 GitHub push payload 的 `after` 字段前 7 位。
- `after` 为空、全 0 或分支删除事件不触发构建。
- 已分配的构建号不回滚；若构建记录创建失败，构建号可能出现空洞，但不会重复。

“连续递增”定义为同一服务的成功分配构建号单调递增且不重复。严格无空洞需要数据库事务锁或独立 counter 表，不作为本次实现目标。

## Redis 用法

新增配置：

- `REDIS_URL`，默认 `redis://127.0.0.1:63790/0`，对齐本地 `docker-compose-dev.yml` 暴露端口。
- `GITHUB_WEBHOOK_DELIVERY_TTL_SECONDS`，默认 `86400`。

Redis key：

- 构建号：`image-build:service:{service_id}:counter`。
- GitHub delivery 幂等：`github-webhook:delivery:{delivery_id}`。

构建号分配：

1. 读取 Redis counter。
2. 若 key 不存在，从 PostgreSQL 中扫描该服务已有自动构建记录的最大 `build_number`。
3. 将 Redis counter 初始化为该最大值。
4. 执行 `INCR` 获取下一个构建号。

Webhook 幂等：

```text
SET github-webhook:delivery:{delivery_id} 1 NX EX <ttl>
```

如果返回失败，说明 GitHub 重试了已处理的 delivery，接口返回已跳过，不重复触发构建。

Redis 不可用时，自动构建入口返回 503，不降级到非原子 PostgreSQL 计数。

## 数据模型

`DockerService` 和 `services` 新增：

- `github_webhook_enabled: bool`，默认 `false`。
- `github_webhook_secret: str`，默认空字符串。

`ImageBuild` 和 `image_builds` 新增：

- `build_number: int`，手动传 tag 的旧式构建为 `0`。
- `commit_sha: str`，没有 commit 的手动构建为空字符串。
- `trigger_type: str`，支持 `Manual` 和 `GithubWebhook`。
- `trigger_ref: str`，例如 `refs/heads/main`。
- `trigger_payload: JSON`，保存精简审计信息。

`trigger_payload` 只保存必要字段：

- `delivery_id`
- `event`
- `repository_full_name`
- `repository_clone_url`
- `repository_ssh_url`
- `ref`
- `after`
- `sender_login`

不保存完整 GitHub payload，避免无意义的大字段和潜在敏感信息扩散。

## GitHub Webhook API

新增公开路由：

```text
POST /api/webhooks/github
```

该路由不挂 SSO 依赖，依赖 GitHub HMAC 签名鉴权。

请求处理：

1. 读取 raw body。
2. 读取 `X-GitHub-Event`、`X-GitHub-Delivery`、`X-Hub-Signature-256`。
3. `ping` 事件返回 `ok`。
4. 非 `push` 事件返回 `skipped`。
5. 对 `push` 事件执行 Redis delivery 幂等检查。
6. 解析 payload 的 repository、ref、after 和 sender。
7. 查找 `build_enabled=True` 且 `github_webhook_enabled=True` 的服务。
8. 用候选服务的 `github_webhook_secret` 校验 `X-Hub-Signature-256`。
9. 用 repository URL 或 `full_name` 匹配服务的 `git_repository`。
10. 只处理 `refs/heads/{service.default_git_branch}`。
11. 调用统一自动构建启动方法，创建 `GithubWebhook` 构建记录并投递后台任务。

响应包含：

- `status`: `queued`、`skipped` 或 `duplicate`。
- `queued`: 已入队构建 ID 和服务 ID 列表。
- `skipped`: 每个跳过原因的简短说明。

## Repository 匹配

GitHub payload 可提供：

- `repository.full_name`
- `repository.clone_url`
- `repository.ssh_url`
- `repository.html_url`

服务配置保存的是 `git_repository`。匹配时对以下形式做归一化：

- `https://github.com/org/repo.git`
- `https://github.com/org/repo`
- `git@github.com:org/repo.git`
- `org/repo`

归一化后相等即可匹配。匹配不到服务时返回 skipped，不报错。

## 构建服务改造

`ImageBuildService` 增加自动构建入口：

```text
start_auto_build_from_commit(project_id, service_id, git_ref, commit_sha, trigger_payload)
```

该入口：

- 校验服务可构建、构建 Agent 在线、无运行中的同服务同 Agent 构建。
- 从 Redis 分配服务维度构建号。
- 生成 image tag 和 resolved image。
- 创建 `ImageBuild`，写入 `build_number`、`commit_sha`、`trigger_type`、`trigger_ref` 和 `trigger_payload`。
- 设置状态为 `Running` 并记录 `started_at`。

现有手动构建入口保留。手动传入 tag 的构建记录：

- `trigger_type = Manual`
- `build_number = 0`
- `commit_sha = ""`
- `trigger_ref = git_branch`
- `trigger_payload = {}`

## Docker Compose 开发环境

`docker-compose-dev.yml` 新增 Redis：

```yaml
redis:
  container_name: devops-control-plane-redis
  image: redis:7-alpine
  ports:
    - "63790:6379"
  command: ["redis-server", "--appendonly", "yes"]
  volumes:
    - ./data/redis:/data
  mem_limit: 256m
```

本地开发默认 `REDIS_URL` 可设为：

```text
redis://127.0.0.1:63790/0
```

如果后续把后端也放进同一个 compose 网络，容器内可覆盖为：

```text
redis://redis:6379/0
```

## 错误处理

- 签名缺失或格式错误返回 401。
- 签名不匹配返回 403。
- Redis 不可用返回 503。
- 服务无 webhook secret 时不参与匹配。
- 非默认分支、删除分支、重复 delivery、无匹配服务均返回 200，并在响应中标记 skipped。
- 已有运行中构建时，跳过该服务并返回 active build 说明。

## 测试

后端测试：

- Redis counter 从 1 开始为同一服务递增。
- 不同服务构建号互不影响。
- Redis counter 缺失时从 PostgreSQL 历史最大 `build_number` 恢复。
- GitHub delivery 重试不会重复创建构建。
- 签名错误不触发构建。
- 非默认分支 push 不触发构建。
- repository URL 不同格式能归一化匹配同一服务。
- 成功 webhook 生成 `api-1-a1b2c3d` 并创建 `GithubWebhook` 构建记录。
- 手动构建保留现有传 tag 行为并写入 `Manual` trigger metadata。

配置与环境测试：

- `docker-compose-dev.yml` 包含 Redis 服务。
- `requirements.txt` 包含 `redis` 依赖。
- 使用 conda 环境 `devops-control-plane` 运行后端测试。

## 前端影响

服务创建和配置页的构建配置区域增加：

- GitHub webhook 开关。
- Webhook secret 输入框。
- Webhook URL 展示为 `/api/webhooks/github`。

BuildsTab 增加展示：

- 构建号。
- commit 短 SHA。
- 触发来源。

首版不要求前端提供 GitHub delivery 详情页，构建详情页展示已有步骤和新增 metadata 即可。
