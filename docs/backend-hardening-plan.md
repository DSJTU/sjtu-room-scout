# 后端加固计划

> 本文件记录 2026-12-04 后端审查后的修复计划、决策与验证结果。目标是在不重写
> 现有领域模型的前提下，把 API 契约、故障期行为和服务层职责收敛到可长期维护的形态。
>
> **状态：已完成。**

## 目标

1. 用类型化契约固定所有 JSON 响应，并由 Python 生成浏览器类型，消除手工重复。
2. 上游故障时快速失败、可观测、可取消，避免每个请求都重新等待超时。
3. 拆分过重的 `service.py`，让参数校验、编排和 wire payload 各自独立。
4. 座位查询只读取候选教室，避免 `minSeats` 冷缓存时请求整栋楼。
5. 修复审查中列出的边界问题，并把部署边界写入 README。

## 非目标与明确决策

- **不改领域规则**：节次、整窗全空、闭楼优先、自习室豁免等行为保持不变。
- **来源故障继续返回 HTTP 200**：响应始终是完整的 availability/board envelope；
  新增机器可读 `code`（如 `source_unavailable`）区分故障与空结果。部分失败继续
  用 `warnings` + 单楼 `error` 表达。改为 502/503 会破坏现有前端对结构化错误
  载荷的读取，本次不做。
- **单进程部署**：内存缓存、single-flight 锁和失败缓存都是进程内的。README 明确
  要求单 worker；限流属于反向代理职责，不在应用内实现。
- **契约由 TypedDict 定义，不引入 Pydantic/FastAPI**：保持最小依赖；生成器输出
  `web/src/contract.ts`，由 `./check` 检查是否过期。
- 现有 `./check` 是唯一总检查入口，所有阶段必须保持其通过。

## 阶段

### Phase 0 — Baseline

- [x] 提交当前已验证的独立项目，建立可分阶段比较的基线。
- [x] 本计划文档随基线提交。

### Phase 1 — Typed contract and generated browser types

- [x] 新增 `room_scout/contract.py`（TypedDict + Literal + error code）。
- [x] 新增 `room_scout/payloads.py`，把 wire payload 从领域层移出。
- [x] `rooms.py` 只保留领域对象与匹配规则。
- [x] 生成 `web/src/contract.ts`；`web/src/types.ts` 只保留请求类型并 re-export。
- [x] 新增精确 key-set 契约测试与生成器一致性测试。
- [x] 更新 README 布局与 `./check`。

验收：`./check` 通过；任何响应字段增删都会让契约测试或生成器检查失败。

### Phase 2 — Query/scout split and structured errors

- [x] 新增 `query.py`（参数校验、`RequestError`/`NotFoundError`）。
- [x] 新增 `scout.py`（编排）；删除 `service.py` 并更新所有 import。
- [x] 错误响应和来源故障载荷增加 `code`；`ErrorPayload` 固定为 `{error, code}`。
- [x] API 响应统一 `Cache-Control: no-store`；新增 500 JSON 错误处理与日志。
- [x] 更新 CLI、测试和生成契约。

验收：`./check` 通过；400/404/500 与来源故障均有稳定 code。

### Phase 3 — Failure resilience

- [x] `CampusClient` 增加失败负缓存（目录/周/单楼快照）。
- [x] 座位读取增加失败负缓存，避免故障期反复打满详情接口。
- [x] 单楼读取、availability、board 增加整体超时预算。
- [x] 应用级日志：上游失败、部分楼栋失败、容量部分失败。
- [x] API 在客户端断开时取消底层任务（availability/board）。
- [x] 新增负缓存、超时和部分失败的测试。

验收：上游全挂时连续请求在负缓存窗口内快速失败；`./check` 通过。

### Phase 4 — Capacity only for candidates

- [x] 容量合并支持 partial 写入，不裁掉其他房间的已知座位。
- [x] `minSeats` 先做非座位匹配，只为候选教室拉取详情。
- [x] 测试断言详情请求数与候选数一致。
- [x] 更新 README 的容量行为说明。

验收：`minSeats` 不因整栋楼详情而变慢；已有缓存不丢失；`./check` 通过。

### Phase 5 — Edge cases, docs, final verification

- [x] 集中整数/文本解析 helper，移除三份 `_int`。
- [x] `default_state_path` 尊重 `XDG_CACHE_HOME`。
- [x] `RoomDay.state` 越界给出明确错误；`AvailabilityQuery` 去掉冗余字段。
- [x] README 记录单 worker、代理限流、来源故障 200+code、契约生成。
- [x] 全量 `./check`，并抽样验证真实上游与故障态。

验收：所有阶段集成通过；文档与行为一致；无未提交改动。

## 验证记录

| 阶段 | 命令 | 结果 |
| --- | --- | --- |
| Baseline | `./check` | 通过（commit `942b37f`） |
| 1 | `./check` | 通过（82 pytest / 21 vitest / build） |
| 2 | `./check` | 通过（83 pytest / 21 vitest / build） |
| 3 | `./check` | 通过（89 pytest / 21 vitest / build） |
| 4 | `./check` | 通过（93 pytest / 21 vitest / build） |
| 5 | `./check` | 通过（106 pytest / 21 vitest / build） |
| Live | 正常上游 + 不可达上游 | 200 envelope；故障 code `source_unavailable`；负缓存后请求 ~0.02s；board 座位 58/58 |
| R1 | `./check` | 通过（109 pytest / 21 vitest / build） |
| R2 | `./check` | 通过（109 pytest / 21 vitest / build） |
| R3 | `./check` | 通过（110 pytest / 21 vitest / build） |
| R3 live | 正常上游 + 不可达上游 | 正常 200；`minSeats` 候选容量后 board 座位 58/58；故障 code `source_unavailable`；负缓存 ~0.014s |

## 提交记录

| 阶段 | commit | message |
| --- | --- | --- |
| Baseline | `942b37f` | `feat: add standalone SJTU room scout` |
| 1 | `a0b16d5` | `feat(contract): type API payloads and generate browser types` |
| 2 | `f3a47aa` | `refactor(backend): split query/scout and structure API errors` |
| 3 | `12081a0` | `fix(upstream): cache failures and bound classroom reads` |
| 4 | `597d4f3` | `perf(capacity): fetch seats only for candidate rooms` |
| 5 | 见 `git log` | 本次收尾 |
| R1 | `c6e8a98` | `fix(capacity): track seat freshness per room` |
| R2 | `76c1a47` | `fix(upstream): cache per-building timeout failures` |
| R3 | `ca651fd` | `fix(contract): reuse domain literals for wire types` |
| Test | `4422ddc` | `test(upstream): keep timeout cache test timing-independent` |

---

## Round 2 — Review fixes

> 2026-12-04 的独立审查发现座位缓存新鲜度、故障重试和契约别名仍有缺口。以下阶段
> 用于收尾；状态随每阶段更新。
>
> **Round 2 状态：已完成。**

### R1 — Per-room seat freshness and selective refetch

- [x] `RoomCapacity` 增加每间教室的 `fetchedAt`；旧缓存回退到楼栋时间戳。
- [x] `capacity` 只读取缺失或过期的教室，不再为一次部分失败重读整栋楼。
- [x] 部分失败/全失败的座位读取写入负缓存；有旧缓存时返回旧缓存而不是让 board 失去座位。
- [x] 测试：过期缓存 + 部分刷新不会延长其他教室的 TTL；部分失败后下一次只重试缺失教室；
      全量读取只在必要时补缺失项。
- [x] 更新 README 的座位缓存/重试说明。

### R2 — Timeout failures enter the negative cache

- [x] 把单楼超时移入 `CampusClient.building_day` 的 `_cached` 读取路径。
- [x] 超时转换为 `CampusUnavailable`，由现有 5 秒负缓存接管。
- [x] 测试：连续两次超时只发起一轮上游请求；返回 `读取超时`。
- [x] 移除 `search.fetch_days` 外层重复超时。

### R3 — Single source for contract literals and final verification

- [x] `contract.py` 复用 `rooms.py` 的 `RoomKind`/`RoomState`/`CourseSource`/`NextKind`。
- [x] 契约测试断言别名来自同一对象；重新生成浏览器契约。
- [x] 全量 `./check` 与真实上游/故障态抽样。
- [x] 更新本计划的验证与提交记录。
