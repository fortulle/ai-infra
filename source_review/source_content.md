# Extracted Source Content

[Normal] 主要痛点（用户反馈思考时间过长，高并发时断连）

[Normal] 1.一次性长 Prompt 场景（每条请求前缀完全独立）：缓存命中率几乎为 0，不仅无法节省 Prefill 算力，还额外增加 RDMA 传输开销，TTFT 收益有限

[Normal] 2.如果 QP（RDMA 连接）数量过多，FabricLevel 交换机带宽仲裁，网卡出现大量 CacheMiss，聚合吞吐反而下降；Mooncake 内部会做 QP 池复用，控制 QP 数量；

[Normal] 3.容器缺少/dev/infiniband设备时，RDMA 系统调用失败，传输引擎静默降级 TCP 模式，传输延迟大幅上涨，TTFT 恶化

[Normal] 4. Coordinator 调度器，当前待解决：热路径 IPC 优化、单点故障、并发读写正确性、接入 SGLang CacheManager

[Normal] 可能的解决方案：

[List Paragraph] 单点故障：主备coordinator，可能增加通信kv

[List Paragraph] 减少显存占用：mtp eagle

[Normal] 3.热路径 IPC 优化：显存池化，服务启动时一次性分配整块 KV 显存池，导出一次句柄并长期复用，减少驱动内核态开销；描述符小数据走专用控制面 QP 池，KV 大数据走数据面主池； 描述符批量打包发送，减少 QP 提交次数，进一步降低热路径延迟。

[Normal] 4.对应2：  Prefill 节点与 Decode 节点之间建立固定 QP 池，所有 KV 缓存传输复用连接； 消除每次请求建连的开销，稳定T_rdma_transfer时延，避免 TTFT 波动； 将 QP 数量控制在最优值，规避 fabric 层仲裁导致的吞吐下降，保证大 KV 传输速度；QP 池预先注册 IPC 共享的 GPU 显存 MR。

[Normal] 5. Coordinator 调度器并发读写正确性

[Normal] 一. 主机侧元数据并发安全: 单线程事件循环 + 哈希分片读写锁

[Normal] 读多写少场景采用读写锁 pthread_rwlock_t：Decode 读取元数据加读锁（可共享）；Prefill 修改元数据加写锁（独占），大幅提升并发

[Normal] 二．GPUIPC 显存内部 KV 数据读写正确性：基于状态机的状态隔离

[Normal] 6. 一次性长 Prompt 场景：启用模型原生稀疏注意力 + FP8 量化

[Normal]   配置 TP+CP 并行拆分长序列计算

[Normal]   PD 架构下落地分块 Prefill + 流水线传输

[Normal]   开启 Streaming Prefill + 长短队列隔离 （关闭长prompt场景下长正文部分缓存）

[Normal]   投机 Prefill/MTP投机

[Normal] Coordinator设计方案

[Normal] Prefill 节点计算出 KVChunk，向 Coordinator 发起写入申请；

[Normal] Coordinator 将目标 IPC 显存对应的 Chunk 状态设置为 WRITING，禁止 Decode 读取；

[Normal] RDMA 通过 QP 池复用，执行 RDMAWrite 写入本机 HIPIPC 共享 GPU 显存；

[Normal] NIXL 的 CQ 队列通知 Coordinator 本次 RDMAWrite 硬件执行完成；

[Normal] Coordinator 配合 hipIPCEvent 确认 GPU 侧无未完成任务；把 Chunk 状态修改为 VALID；

[Normal] Decode 进程向 Coordinator 查询 Chunk 状态；只有 VALID 状态，才通过 HIPIPC 映射读取显存；

[Normal] Coordinator 做 LRU 淘汰时：状态置为 EVICT，等待所有进程取消 IPC 映射（引用计数 = 0）之后，通知原始 Worker 执行 hipFree 释放显存。

[Normal] 五、额外兜底机制（生产环境必备）

[Normal] 引用计数校验

[Normal] Coordinator 维护全局 ref_count，配合 hipIPC 内部驱动的引用计数做双重校验；如果驱动引用计数和 Coordinator 记录不一致，则判定异常，强制关闭 IPC 映射，防止显存泄漏；

[Normal] 数据校验

[Normal] 每一个 KVChunk 附带 CRC32 校验值；Prefill 写入完成计算校验值；Decode 读取之后校验，如果校验失败，则作废该 KV，重新执行 Prefill；解决静默数据损坏；

[Normal] 超时保护

[Normal] WRITING 状态设置超时时间，如果 RDMA 长时间没有完成，Coordinator 强制重置状态，释放 QP 资源，防止死锁；

[Normal] 并发读写测试：压测场景下多节点并发写入、高频 LRU 驱逐、IPC 句柄反复打开关闭，模拟极端并发验证正确性。
