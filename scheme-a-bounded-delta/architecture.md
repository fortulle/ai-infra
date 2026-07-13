# 方案 A：两台 8 卡 MI308X 的有界增量架构

> 生产导向决策稿 | SGLang PD 分离、单机 TP8/EP8、Mooncake 分层缓存 | 2026-07-10

## 1. 决策摘要

方案 A 保留上版架构的主边界：两台 8 卡 AMD Instinct MI308X 分别承担 Prefill 与 Decode，单机内采用 TP8/EP8，跨机只传请求级 KV；存储机运行 Mooncake L3，但 L3 永远是可丢弃、可超时、可重算的非权威缓存。

本次优化只增加三个高价值闭环：

- 请求按“短交互、复用型、一次性长 Prompt”分流，避免低命中长文本污染 L3 和挤占 RDMA。
- Prefill 按 chunk 计算并增量发送 KV，使后续 Prefill 计算与前序 KV 迁移重叠，降低完整 Prompt 结束后的尾部传输等待。
- 每台计算机一个本地 Coordinator，启动时一次性完成 HIP IPC 与 MR 注册，热路径只传 descriptor；通过 epoch、generation 和完整状态机处理并发、取消、超时与重启。

**推荐结论：** 方案 A 是现有三机条件下的生产候选。它不承诺 GPU 热备，也不把 TP+CP、MTP/EAGLE 或 Coordinator 热切换塞进首个上线版本。

## 2. 设计原因与关键修正

### 2.1 为什么继续坚持整机 1P1D

GLM 类 MoE 模型的专家通信发生在大量稀疏层内。若做跨机 EP16，每层都会产生跨机 token dispatch/combine，并与 P→D KV 和 L3 流量争抢同一网络。两台主机都能各自承载完整 TP8 模型，因此跨机 EP16 没有权重容量上的必要性，却显著扩大延迟和故障域。

整机 1P1D 把跨机边界压缩为一次请求级 KV 迁移：Prefill 可以为长输入优化调度，Decode 可以稳定维持 token batch，且两侧保持相同 TP/EP 几何，避免额外 KV layout 转换。

### 2.2 为什么缓存必须看复用证据

Mooncake L3 的收益来自“远端读取比重算便宜”。一次性长 Prompt 的可复用前缀接近零时，lookup、序列化、网络读取和写回都是纯开销。方案 A 不再对所有长 Prompt 执行同一套缓存策略，而是先判断复用价值：

- 已知系统 Prompt、共享工具描述、稳定知识前缀进入 L3 候选。
- 一次性用户正文直接 bypass 远端读写，只保留本请求需要的 PD 迁移。
- 不确定流量先 shadow 记录命中机会，不进入同步读取路径。

### 2.3 为什么 Coordinator 采用 fail-stop 而不是复制全部 KV

Coordinator 的权威信息是 arena、descriptor、epoch、generation 与引用关系，不是业务数据本身。KV 可通过重算恢复。为 Coordinator 高可用复制大块 KV 会增加带宽、HBM/DRAM 占用和双写一致性复杂度，反而伤害热路径。

方案 A 采用每主机单写者 Coordinator：进程异常时立即 fence 旧 epoch，所有未完成 chunk 作废并由请求级重试或重算恢复。该设计牺牲透明秒级接管，换取可验证的一致性和更小开发半径。

### 2.4 两种失败语义必须分开

- **PD 数据面 fail-closed：** RDMA preflight 不通过、实际 transport 变为 TCP、QP/session 超上限时，该 P/D backend 不得加入服务池。
- **L3 缓存 fail-open：** Master、Store、DRAM、NVMe 或 L3 网络异常时，lookup 立即按 miss 返回，写入丢弃或排队，主请求继续重算。

## 3. 目标拓扑

![方案 A 三机拓扑](topology.png)

图 1. 单机 TP8/EP8，跨机只保留有界 PD KV 通道；L3 为低优先级、可熔断数据面。

### 3.1 计算节点 A：Prefill

- 8×MI308X 运行一个 SGLang Prefill 实例，TP8/EP8 限制在单机内。
- HBM 保存权重、活跃 Prefill KV 与固定大小 KV arena；Host DRAM 作为 NUMA-local L2。
- Prefill Coordinator 持有本机 IPC handle、MR 与 descriptor ring，按 host-pair/rail 复用少量长期 QP。
- 对复用型请求执行 L1→L2→L3 前缀查询；对一次性长正文跳过远端缓存。

### 3.2 计算节点 B：Decode

- 8×MI308X 运行一个 SGLang Decode 实例，保持与 Prefill 相同的 TP8/EP8 几何。
- Decode 在通知 Prefill 传输前预留目标页，防止热路径边传边抢页。
- 只有完整 layer/rank/token-range group 进入 READY，随后提交 Decode scheduler。
- 活跃会话 KV 留在 HBM；首版不让 Decode token loop 同步访问 L3。

### 3.3 存储节点：Mooncake L3

- Master 管理对象元数据、租约、命名空间、完成状态和回收，不转发大块数据。
- Store 使用独占 DRAM global segment；NVMe 仅承担异步容量层，不作为 P→D 中转站。
- L3 使用独立端口、队列、限速器和指标；优先级始终低于当前请求的 PD KV。
- 单存储节点是可接受的缓存故障域，因为故障结果是 miss/recompute，而不是服务正确性丢失。

## 4. 请求分类与 Admission

首版分类器应保持确定性，输入只使用 token 数、命名空间、前缀注册信息、历史 token-hit 与队列水位；不引入额外模型。

| 请求类别 | 判定依据 | L3 策略 | PD 策略 | 调度策略 |
|---|---|---|---|---|
| 短交互 | Prompt 低于生产短请求分位阈值，输出延迟敏感 | 仅查询已知热共享前缀；不写普通正文 | 普通 chunk；短队列高权重 | 独立短队列，限制长任务抢占 |
| 复用型 | 已注册共享前缀，或历史 token-hit 超过 break-even | timeout read；命中后只算后缀；选择性异步写 | 命中后传完整 Decode 所需 KV | 以净 TTFT 收益和 L3 水位 admission |
| 一次性长 Prompt | Prompt 高于长请求分位阈值，预期复用低 | body bypass；可保留已知系统前缀 | chunked Prefill + 增量 KV 迁移 | 独立长队列、并发配额与最大 inflight bytes |
| 不确定 | 无足够历史证据 | shadow 观测，不同步读 | 普通 PD | 收集收益数据后再升级策略 |

阈值不在设计阶段写死。`S_short`、`S_long`、`R_min` 与 L3 timeout 应通过生产 replay 标定，并按模型 revision 与租户命名空间版本化。

Admission 同时约束以下量：Prefill queue age、Decode batch slots、目标 KV 页、Coordinator inflight bytes、QP outstanding WR、NIC 利用率和 L3 token bucket。任一热路径量达到硬上限时，系统应拒绝或排队新请求，不能让隐藏队列无限增长。

## 5. 端到端数据流

### 5.1 复用型请求

1. Gateway 生成 request ID、model/cache namespace、generation，并匹配前缀注册表。
2. Decode 预留 KV 目标页；失败则 admission 拒绝，不启动 Prefill。
3. Prefill 在本地 L1/L2 查询，再在 L3 timeout 子预算内查询最长可复用前缀。
4. L3 命中部分提升到本地，Prefill 只计算后缀；miss 或超时直接重算。
5. 每完成一个可传输 chunk，Prefill 发布 descriptor，Coordinator 通过持久 QP 传到 Decode 预留页。
6. Decode 校验 namespace、epoch、generation、rank/layer/token range 和 group completeness，完整 Prompt 的所有 group READY 后进入 Decode scheduler。
7. 观察到稳定复用证据时，Prefill 异步写入热点前缀；写失败不影响当前请求。

### 5.2 一次性长 Prompt

1. 分类器保留已知共享系统前缀，但将用户长正文标记为 `cache_bypass_body`。
2. Prefill scheduler 按校准后的 chunk 大小执行 chunked Prefill，限制单请求连续占用。
3. 已完成 chunk 的 KV 立即进入 PD 队列，与后续 chunk 计算重叠。
4. L3 lookup/write 不进入正文热路径，降低 NIC 竞争与缓存污染。
5. Decode 在完整 Prompt KV 到齐后开始生成；增量传输的收益来自隐藏尾部 transfer，而不是提前错误启动 Decode。

### 5.3 取消与超时

- Gateway cancel 传播到 P/D Coordinator，未提交 WR 立即撤销，已提交 WR 完成后丢弃。
- chunk 转入 ABORTED，释放仅在 refcount 为零且 CQ/GPU 事件完成后执行。
- descriptor lease 超时或 generation 不匹配时拒绝 READY；同一请求是否重试由请求级幂等策略决定。

## 6. Coordinator 与 KVChunk 生命周期

Coordinator 不是新的集中式 KV 缓存，而是每台计算主机上的本地传输所有者。它把 rank 级内存暴露、跨机连接和 chunk 生命周期收敛成一个有界接口，使请求热路径不再重复注册内存或创建连接。

其正确性边界由“单写状态、版本围栏、完整 group 和延迟回收”共同构成。任何旧 epoch、取消或完整性失败都先隔离，再等待异步事件结束后回收，不能为了降低表面错误率跳过状态检查。

![KVChunk 并发状态机](state-machine.png)

图 2. 所有状态转换由所属 Coordinator shard 单写；epoch/generation 防止旧 descriptor 在重启后复活。

### 6.1 Arena 与注册

- 每个 rank 启动时从固定 HBM arena 切出 page/chunk，不在请求热路径执行大块 `hipMalloc`。
- HIP IPC handle 和 NIC MR 只在进程启动或显式扩容时注册，注册结果带 arena generation。
- rank 到本机 Coordinator 使用 shared-memory descriptor ring 或 Unix domain socket；descriptor 只包含地址偏移、范围、长度、校验元数据和事件句柄。
- 跨机控制 descriptor 与大块数据使用独立 QP/队列，避免小控制消息被大传输 head-of-line blocking。

### 6.2 状态与原子性

| 状态 | 进入条件 | 允许操作 | 离开条件 |
|---|---|---|---|
| FREE | refcount=0，旧事件已完成 | 分配 | 生成新 generation 后到 RESERVED |
| RESERVED | 目标页和范围已登记 | 写入准备、取消 | writer 获得所有权到 WRITING |
| WRITING | Prefill/GPU 或 RDMA 正在写 | 记录 CQ/event | 网络与 GPU 可见性条件满足到 READY |
| READY | 元数据、范围、generation 和 group 完整 | 增加 reader ref | Decode 获取到 READING |
| READING | Decode 正在消费 | 只读、引用计数 | 最后 reader 释放到 RETIRING |
| RETIRING | 等待所有异步事件完成 | 回收检查 | 安全回收到 FREE |
| ABORTED | cancel、timeout、旧 epoch | 禁止新 reader | 引用与事件清零后回收 |
| POISONED | 越界、错配、完整性失败 | 隔离、告警、整组重算 | 仅由清理流程回收 |

状态写入由 Coordinator shard 单写，跨线程通过消息传递交接。不要同时依赖“单线程事件循环”和大面积共享读写锁；确需共享读路径时才使用明确、可度量的细粒度锁。

### 6.3 完成与完整性

RDMA CQ completion 只能证明网络操作到达了相应完成语义，不能在所有 ROCm/NIC 组合上自动证明 GPU consumer 已可见。上线前必须通过以下 qualification：

- 使用目标 MI308X、NIC、ROCm、固件和 Mooncake 版本验证 GPU memory ordering。
- 只有 CQ 与对应 HIP event/fence 条件均满足才允许 READY。
- 生产始终检查边界、长度、namespace、epoch、generation、rank/layer/token range 和 group bitmap。
- 完整 GPU-side CRC 在 qualification 与故障排查模式启用；生产 checksum 比例按性能测试校准，任何采样失败都将整组置为 POISONED 并重算。

## 7. QP、网络与带宽治理

### 7.1 启动 Preflight

P/D backend 只有同时满足以下条件才注册到 Gateway：

- 容器可见正确 RDMA device，`/dev/infiniband`、GID/MTU/link state 与 fabric IP 匹配。
- GPU→NIC→NUMA 映射符合部署清单；pinned memory、memlock 与 MR 注册探针成功。
- 一次 GPU-direct 或 host-staging 并发读写探针通过，数据校验无误。
- 实际 transport、QP/session/MR 数与配置上限一致；禁止仅根据配置文本推断已复用连接。
- PD 路径若落到 TCP，backend 直接 unhealthy；TCP 只允许管理控制面或独立 standalone 模式。

### 7.2 有界连接模型

每个 host-pair、每个 rail 使用一个 Coordinator-owned endpoint；需要 striping 时只增加少量固定 QP。QP 数不得随 TP rank 或请求并发线性增长。必须暴露 `effective_qp_count`、`session_count`、`mr_count`、`transport`、`outstanding_wr` 与 CQ error。

### 7.3 优先级

1. 当前请求 P→D KV。
2. 本机 L2 promotion 与必要 page movement。
3. L3 DRAM hit。
4. L3 write、NVMe offload、GC 与校验扫描。

L3 使用独立 token bucket。当 PD queue age 或 NIC 利用率达到预警阈值时，先暂停 L3 写，再取消 L3 read，最后对新长请求限流。

## 8. 容量与参数标定

关键容量必须由固定版本运行时实测，不从模型配置猜测：

| 参数 | 含义 | 用途 |
|---|---|---|
| `B_kv_token` | 完整模型每 token 逻辑 KV 字节 | HBM/L2/L3 token 容量 |
| `B_kv_rank_token` | 单 rank 实际传输字节 | PD 带宽和 chunk 大小 |
| `W_model` | 每 GPU 常驻权重 | HBM 固定预算 |
| `W_runtime` | workspace、graph、通信 buffer、碎片 | HBM 安全余量 |
| `T_recompute(n)` | 重算 n token 的 Prefill 时间 | L3 break-even |
| `T_l3(n)` | lookup、远端读、promotion 与安全余量 | L3 timeout 与 admission |

L3 仅在 `T_l3(n) < T_recompute(n)` 且历史 token-hit 达到最低收益阈值时开启同步读取。chunk 大小通过“Prefill kernel 效率、descriptor 开销、传输重叠率和取消浪费”四项扫描选择，不使用单一经验常数。

## 9. 故障、恢复与回滚

| 故障 | 自动行为 | 回滚边界 |
|---|---|---|
| Coordinator 崩溃 | 新 epoch fence 旧 descriptor；inflight ABORTED；请求重试或重算 | 摘除该 P/D pair，必要时重启为 standalone |
| RDMA 不可用或 TCP fallback | backend 不入池或立即摘流 | 关闭 PD，进入已演练 standalone 路径 |
| L3 Master/Store 不可达 | circuit breaker，lookup=miss，停止写入 | `cache_bypass=on`，不影响 Decode 正确性 |
| L3 慢或满 | 取消 prefetch，暂停写，降低后台 I/O | 保留 P→D 带宽，后台清理 |
| chunk 错配/损坏 | 整组 POISONED，不消费部分 KV | 重算该 Prompt；零容忍静默错误 |
| Prefill 或 Decode 主机故障 | 1P1D 服务不可用 | 幸存节点完整模型重载为 standalone；分钟级 RTO |
| 长请求过载 | 长队列 admission 限流 | 短队列保底，拒绝继续堆积 hidden queue |

两台 GPU 主机无法提供真正热 canary 或热备。上线 1P1D 必须接受维护窗口和分钟级重载回退；若业务要求秒级切换，需要增加第三台可承载完整模型的 GPU 节点。

## 10. 可观测性与 Go/No-Go

### 10.1 必备指标

- 请求：分类结果、prompt/output tokens、TTFT/TPOT/E2E、queue age、取消与断流。
- PD：chunk bytes、transfer latency、overlap ratio、inflight、old-generation reject、ABORTED/POISONED、effective QP/session/MR、实际 transport。
- Cache：request/token/bytes hit、body bypass、lookup/write latency、miss overhead、write amplification、DRAM/NVMe 水位。
- 硬件：HBM、GPU/XGMI、NIC 吞吐/重传/CQ error/ECN/PFC、NUMA/pinned memory、NVMe await/queue depth。
- 正确性：range mismatch、group incomplete、checksum failure、跨 namespace/version 拒绝和重复 Decode 提交。

### 10.2 Go/No-Go 门槛

数值由现有 vLLM TP8×2 与 SGLang standalone 基线标定，但判定逻辑固定：

- 相同 SLO 下 goodput 有统计显著净提升，且短请求 TTFT/TPOT 不劣化超过批准预算。
- 一次性长 Prompt 的 cache bypass 相比全量 L3 策略降低网络字节、queue age 或 TTFT，且无正确性退化。
- rank-scaled QP、未告警 TCP fallback、hidden queue 持续增长任一出现即 No-Go。
- 所有 corruption、旧 generation 和 partial group 均被拒绝；静默 KV 错配为零容忍。
- L3 下线演练期间请求可重算，PD 热路径不被 L3 阻塞。
- `pd_off`、`cache_bypass`、`ep_backend_off` 与 standalone 重载均实际演练通过。

## 11. 分阶段上线

1. **A0 基线与版本冻结：** 固定 ROCm、PyTorch、SGLang、MORI、Mooncake、AITER/TileLang 和模型 revision；完成 golden corpus 与生产 replay。
2. **A1 分类与 L3 策略：** 在 standalone/cache-first 模式加入请求分类、body bypass、shadow write 和 L3 熔断，先证明净收益。
3. **A2 Coordinator 单机原型：** 验证 arena、IPC/MR 一次注册、状态机、取消和回收；通过并发与故障注入。
4. **A3 维护窗口 PD：** L3 关闭，验证整机 1P1D、QP 上限、incremental transfer、RDMA fail-closed 和 standalone 回滚。
5. **A4 PD+L3 组合：** 先 shadow，再只对 reuse-heavy cohort 开 read；建立独立带宽预算。
6. **A5 生产化：** 峰值与完整业务周期压测、值班手册、容量水位、升级/purge、定期故障演练。

任何阶段失败只回退本阶段 feature flag，不跨阶段同时排查多个新变量。

## 12. 优点与缺点

### 优点

- 把一次性长 Prompt 从低收益缓存流量中剥离，直接针对“thinking time 长、并发断流”的主要症状。
- chunked Prefill 与增量 KV 传输可重叠计算和网络，同时不改变 Decode 正确启动条件。
- QP、MR、arena 与状态转移均有硬上限和可观测契约，历史连接膨胀问题可被直接验收。
- L3 fail-open，Coordinator fail-stop，失败语义清晰，回滚路径可演练。
- 保持单机 TP8/EP8 和相同 P/D 几何，避免引入跨机专家通信和 KV layout staging。

### 缺点

- 整机 1P1D 占满两台 GPU 主机，没有在线热冗余；故障回退是完整模型重载。
- 若上游 SGLang/Mooncake 仍不能提供 host-level QP 复用，需要自研 Coordinator 热路径。
- 分类器阈值、chunk 大小、checksum 策略和 L3 break-even 都依赖真实生产标定。
- Coordinator 状态机、取消与 GPU ordering qualification 增加测试矩阵和发布门槛。
- 单存储节点仍可能成为 L3 容量/带宽热点，只能通过限速和 fail-open 控制影响。

## 13. 开发半径

| 工作包 | 主要影响面 | 估算工程量 | 风险 | 独立回滚 |
|---|---|---:|---|---|
| A0 可观测与 preflight | 部署脚本、Exporter、Gateway backend health | 15–25 人日 | 低 | 关闭新健康检查，保留旧服务 |
| A1 请求分类与缓存准入 | Gateway/SGLang adapter、HiCache policy、Mooncake namespace | 20–35 人日 | 中 | `cache_bypass=all` 或旧 cache policy |
| A2 Coordinator 与状态机 | SGLang KV manager、HIP IPC/MR、descriptor ring、Mooncake transfer adapter | 60–100 人日 | 高 | 关闭 shared coordinator，回上游 transfer/standalone |
| A3 chunked PD 与 admission | Prefill scheduler、Decode prealloc、P/D connector、流控 | 30–50 人日 | 高 | `pd_off`，恢复双 standalone |
| A4 故障注入与生产化 | replay、chaos、告警、手册、升级/purge | 25–45 人日 | 中 | 按 feature flag 分层关闭 |

总体约 **150–255 人日**。若上游版本已验证解决 host-level QP 复用，可减少约 50–90 人日；若需同时补齐 ROCm GPU-direct 适配和 NIC 固件问题，需另计平台工程周期。多人并行的现实日历周期约 10–16 周，取决于维护窗口和生产 replay 数据可用性。

代码影响面预计集中在 5 个边界：Gateway/admission、SGLang scheduler/KV manager、PD connector、Mooncake transfer/cache adapter、observability/test harness。方案 A 不修改模型结构，不引入新的权重格式，也不要求跨机 EP。

## 14. 配置与验收清单

- 版本：ROCm、driver/firmware、PyTorch、SGLang、MORI、Mooncake、模型 revision 全部固定并可回溯。
- 拓扑：GPU→NIC→NUMA 映射、rail、fabric IP、GID、MTU、PFC/ECN 或 IB subnet 经部署清单验证。
- 资源：HBM arena、Host pinned DRAM、Store DRAM、NVMe 水位与并发上限均显式配置。
- 隔离：P→D、L3 read、L3 write/NVMe 后台流量使用独立队列和限速。
- 正确性：golden corpus、长上下文、tool call、JSON、流式断连、取消、重放和 corruption 全覆盖。
- 回滚：PD off、cache bypass、EP backend off、standalone 重载与 namespace purge 均有演练记录。

## 15. 来源到决策的映射

| 文档信息 | 方案 A 决策 | 处理方式 |
|---|---|---|
| 一次性长 Prompt cache hit 接近零 | body bypass，保留已知共享前缀 | 采纳并细化为请求分类器 |
| QP 过多导致网络争用 | host-level 持久有界 QP pool | 采纳，增加实际 QP 指标与启动断言 |
| 缺少 RDMA device 会落 TCP | PD fail-closed，不允许静默 TCP | 强化为 backend 注册门槛 |
| 预分配 HBM、HIP IPC/MR 一次注册 | 固定 arena + descriptor 热路径 | 采纳 |
| WRITING/VALID/EVICT 状态 | 八态生命周期 + epoch/generation | 扩展并补齐取消、读取和隔离语义 |
| Coordinator 主备 | 单写者、epoch fencing、重算恢复 | 修正，避免默认复制 KV |
| RDMA CQ + HIP event | qualification 后作为 READY 条件 | 采纳但不假设所有平台天然成立 |
| 全量 CRC32 | qualification 全量、生产校准策略 | 修正，避免固定吞噬热路径带宽 |
| TP+CP、MTP/EAGLE | 不进入 A，移到方案 C 独立实验 | 延后，避免变量耦合 |
