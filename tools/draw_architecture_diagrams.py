from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
FONT_REGULAR = Path(r"C:\Windows\Fonts\msyh.ttc")
FONT_BOLD = Path(r"C:\Windows\Fonts\msyhbd.ttc")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_BOLD if bold else FONT_REGULAR), size=size)


def rounded_box(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], fill: str,
                outline: str = "#263238", width: int = 3, radius: int = 16) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def centered_lines(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], lines: Iterable[str],
                   sizes: Iterable[int], colors: Iterable[str] | None = None,
                   bold_first: bool = True, gap: int = 8) -> None:
    items = list(lines)
    sizes_list = list(sizes)
    colors_list = list(colors or ["#17212B"] * len(items))
    metrics = []
    for index, (line, size) in enumerate(zip(items, sizes_list)):
        f = font(size, bold=bold_first and index == 0)
        bbox = draw.textbbox((0, 0), line, font=f)
        metrics.append((line, f, bbox[2] - bbox[0], bbox[3] - bbox[1]))
    total_h = sum(item[3] for item in metrics) + gap * (len(metrics) - 1)
    y = xy[1] + (xy[3] - xy[1] - total_h) / 2
    for (line, f, w, h), color in zip(metrics, colors_list):
        x = xy[0] + (xy[2] - xy[0] - w) / 2
        draw.text((x, y), line, font=f, fill=color)
        y += h + gap


def arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color: str,
          width: int = 6, head: int = 16) -> None:
    draw.line([start, end], fill=color, width=width)
    import math

    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    left = (end[0] - head * math.cos(angle - math.pi / 6), end[1] - head * math.sin(angle - math.pi / 6))
    right = (end[0] - head * math.cos(angle + math.pi / 6), end[1] - head * math.sin(angle + math.pi / 6))
    draw.polygon([end, left, right], fill=color)


def label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, color: str = "#37474F",
          size: int = 27, anchor: str = "mm", bold: bool = False) -> None:
    draw.text(xy, text, font=font(size, bold=bold), fill=color, anchor=anchor)


def build_a_topology(path: Path) -> None:
    img = Image.new("RGB", (2400, 1380), "#F7F9FB")
    d = ImageDraw.Draw(img)
    label(d, (1200, 58), "方案 A：三机生产候选拓扑", "#17212B", 42, bold=True)
    label(d, (1200, 108), "单机 TP8/EP8 · 有界 PD KV · L3 可熔断重算", "#546E7A", 26)

    # Gateway and admission band
    rounded_box(d, (500, 150, 1900, 295), "#FFFFFF", "#455A64", 3)
    centered_lines(
        d,
        (500, 150, 1900, 295),
        ["Gateway + Admission", "短交互 / 复用型 / 一次性长 Prompt", "queue age · KV page · inflight bytes · NIC 水位"],
        [31, 27, 23],
        ["#17212B", "#00796B", "#546E7A"],
    )

    # Compute host frames
    rounded_box(d, (90, 385, 1110, 1055), "#EAF4F2", "#00796B", 5, 22)
    rounded_box(d, (1290, 385, 2310, 1055), "#EEF3FA", "#315C8A", 5, 22)
    label(d, (600, 425), "计算节点 A：Prefill · 8×MI308X", "#005B50", 31, bold=True)
    label(d, (1800, 425), "计算节点 B：Decode · 8×MI308X", "#264F78", 31, bold=True)

    a_boxes = [
        ((170, 490, 1030, 610), "#FFFFFF", ["SGLang Prefill", "TP8 + EP8（单机内）"]),
        ((170, 650, 560, 810), "#FFF7E6", ["L1 HBM", "权重 / 活跃 KV", "固定 KV arena"]),
        ((640, 650, 1030, 810), "#FFFFFF", ["L2 Host DRAM", "Pinned / NUMA-local", "显式容量水位"]),
        ((170, 855, 1030, 995), "#FFFFFF", ["Prefill Coordinator", "HIP IPC + MR 一次注册 · descriptor ring", "每 host-pair/rail 少量持久 QP"]),
    ]
    b_boxes = [
        ((1370, 490, 2230, 610), "#FFFFFF", ["SGLang Decode", "TP8 + EP8（相同几何）"]),
        ((1370, 650, 1760, 810), "#FFF7E6", ["L1 HBM", "活跃会话 KV", "Decode batch"]),
        ((1840, 650, 2230, 810), "#FFFFFF", ["L2 Host DRAM", "可选本机降层", "不进 token loop"]),
        ((1370, 855, 2230, 995), "#FFFFFF", ["Decode Coordinator", "目标页预留 · group 完整性", "epoch / generation / 状态机"]),
    ]
    for xy, fill, lines in a_boxes + b_boxes:
        rounded_box(d, xy, fill, "#607D8B", 2)
        centered_lines(d, xy, lines, [27, 23, 21][: len(lines)], bold_first=True)

    # Internal arrows and PD path
    arrow(d, (600, 610), (370, 650), "#00796B", 5)
    arrow(d, (600, 610), (835, 650), "#00796B", 5)
    arrow(d, (370, 810), (370, 855), "#00796B", 5)
    arrow(d, (1800, 610), (1565, 650), "#315C8A", 5)
    arrow(d, (1800, 610), (2035, 650), "#315C8A", 5)
    arrow(d, (1565, 810), (1565, 855), "#315C8A", 5)
    arrow(d, (1030, 925), (1370, 925), "#D1495B", 10, 25)
    label(d, (1200, 875), "P→D 热路径：chunked KV", "#B12F43", 27, bold=True)
    label(d, (1200, 965), "RDMA fail-closed · 禁止静默 TCP", "#B12F43", 23)

    # Gateway arrows
    arrow(d, (850, 295), (600, 385), "#455A64", 5)
    arrow(d, (1550, 295), (1800, 385), "#455A64", 5)

    # L3 band
    rounded_box(d, (270, 1130, 2130, 1320), "#FFFFFF", "#C17C00", 4, 20)
    centered_lines(
        d,
        (270, 1130, 2130, 1320),
        ["存储节点：Mooncake 非权威 L3", "Master（元数据/租约） · Store DRAM segment · NVMe 异步容量层", "复用型 timeout read / selective write · 一次性长 body bypass · L3 fail-open"],
        [30, 24, 23],
        ["#8A5900", "#37474F", "#00796B"],
    )
    arrow(d, (530, 1055), (760, 1130), "#C17C00", 5)
    arrow(d, (1870, 1055), (1640, 1130), "#C17C00", 5)
    label(d, (1200, 1090), "低优先级、独立限速", "#8A5900", 22, bold=True)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, dpi=(200, 200))


def build_a_state_machine(path: Path) -> None:
    img = Image.new("RGB", (2400, 1250), "#F7F9FB")
    d = ImageDraw.Draw(img)
    label(d, (1200, 60), "KVChunk 生命周期与异常隔离", "#17212B", 42, bold=True)
    label(d, (1200, 110), "Coordinator shard 单写 · epoch / generation fence · refcount + CQ + HIP event", "#546E7A", 25)

    states = {
        "FREE": ((90, 400, 360, 560), "#FFFFFF", "可分配\nrefcount=0"),
        "RESERVED": ((450, 400, 760, 560), "#FFF7E6", "目标页/范围\n已登记"),
        "WRITING": ((850, 400, 1160, 560), "#FDECEC", "GPU/RDMA\n正在写"),
        "READY": ((1250, 400, 1560, 560), "#EAF4F2", "校验与 group\n完整"),
        "READING": ((1650, 400, 1960, 560), "#EEF3FA", "Decode 消费\n只读"),
        "RETIRING": ((2050, 400, 2320, 560), "#F1F3F5", "等待事件\n安全回收"),
        "ABORTED": ((610, 820, 1050, 1000), "#FFF1F1", "取消 / timeout / 旧 epoch\n禁止新 reader"),
        "POISONED": ((1350, 820, 1790, 1000), "#F7E8ED", "越界 / 错配 / 校验失败\n整组隔离重算"),
    }
    for name, (xy, fill, desc) in states.items():
        rounded_box(d, xy, fill, "#455A64", 3, 16)
        title_y = xy[1] + 42
        label(d, ((xy[0] + xy[2]) // 2, title_y), name, "#17212B", 28, bold=True)
        parts = desc.split("\n")
        for idx, part in enumerate(parts):
            label(d, ((xy[0] + xy[2]) // 2, title_y + 48 + idx * 35), part, "#546E7A", 21)

    centers = {name: ((xy[0] + xy[2]) // 2, (xy[1] + xy[3]) // 2) for name, (xy, _, _) in states.items()}
    main = ["FREE", "RESERVED", "WRITING", "READY", "READING", "RETIRING"]
    for left, right in zip(main, main[1:]):
        lxy = states[left][0]
        rxy = states[right][0]
        arrow(d, (lxy[2], centers[left][1]), (rxy[0], centers[right][1]), "#00796B", 6, 18)
    arrow(d, (2185, 560), (225, 560), "#607D8B", 5, 18)
    label(d, (1200, 610), "所有异步事件完成后回到 FREE", "#455A64", 23, bold=True)

    # Error transitions
    arrow(d, (1005, 560), (830, 820), "#D1495B", 5)
    arrow(d, (1405, 560), (1570, 820), "#8E3557", 5)
    arrow(d, (1805, 560), (1570, 820), "#8E3557", 5)
    label(d, (765, 690), "cancel / lease timeout", "#B12F43", 21, bold=True)
    label(d, (1650, 690), "range / generation / integrity", "#78304D", 21, bold=True)
    arrow(d, (830, 1000), (225, 1000), "#D1495B", 5)
    arrow(d, (1570, 1000), (225, 1060), "#8E3557", 5)
    arrow(d, (225, 1000), (225, 560), "#607D8B", 5)
    label(d, (1090, 1085), "refcount=0 且 CQ/HIP event 已完成后统一回收；POISONED 产生高优先级告警", "#455A64", 23, bold=True)

    rounded_box(d, (420, 180, 1980, 300), "#FFFFFF", "#607D8B", 2)
    centered_lines(
        d,
        (420, 180, 1980, 300),
        ["READY 的必要条件", "namespace + epoch + generation + rank/layer/token-range + group bitmap 均匹配", "RDMA CQ 与经平台验证的 GPU 可见性条件同时满足"],
        [28, 22, 22],
        ["#17212B", "#315C8A", "#00796B"],
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, dpi=(200, 200))


def build_c_topology(path: Path) -> None:
    img = Image.new("RGB", (2400, 1420), "#F7F9FB")
    d = ImageDraw.Draw(img)
    label(d, (1200, 58), "方案 C：激进实验拓扑", "#17212B", 42, bold=True)
    label(d, (1200, 108), "以方案 A 为控制组 · profile 隔离 · 元数据主备 · 单变量闸门", "#546E7A", 25)

    rounded_box(d, (420, 150, 1980, 285), "#FFFFFF", "#455A64", 3)
    centered_lines(
        d,
        (420, 150, 1980, 285),
        ["Gateway + Experiment Orchestrator", "scheme_a_control / C1 / C2 / C3 / C4 / C5", "experiment_id · config fingerprint · cohort admission"],
        [30, 25, 22],
        ["#17212B", "#8E3557", "#546E7A"],
    )

    rounded_box(d, (70, 365, 1125, 1080), "#EAF4F2", "#00796B", 5, 22)
    rounded_box(d, (1275, 365, 2330, 1080), "#EEF3FA", "#315C8A", 5, 22)
    label(d, (598, 405), "计算节点 A：Prefill · 8×MI308X", "#005B50", 30, bold=True)
    label(d, (1802, 405), "计算节点 B：Decode · 8×MI308X", "#264F78", 30, bold=True)

    # Prefill profiles
    rounded_box(d, (145, 470, 1050, 585), "#FFFFFF", "#607D8B", 2)
    centered_lines(d, (145, 470, 1050, 585), ["Prefill Profile Selector", "每轮只启用一个主变量"], [27, 22])
    rounded_box(d, (145, 625, 550, 795), "#FFFFFF", "#00796B", 2)
    centered_lines(d, (145, 625, 550, 795), ["A-Control", "TP8 / EP8", "chunked PD"], [26, 23, 21], ["#005B50", "#17212B", "#546E7A"])
    rounded_box(d, (645, 625, 1050, 795), "#FFF4E8", "#C17C00", 2)
    centered_lines(d, (645, 625, 1050, 795), ["C2 / C3", "TP4×CP2 / EP4 候选", "Sparse / FP8 独立开关"], [26, 21, 20], ["#8A5900", "#17212B", "#546E7A"])
    rounded_box(d, (145, 850, 550, 1015), "#FFFFFF", "#8E3557", 2)
    centered_lines(d, (145, 850, 550, 1015), ["Coordinator Primary", "data QP · 单写", "epoch + fencing token"], [25, 21, 20])
    rounded_box(d, (645, 850, 1050, 1015), "#F7E8ED", "#8E3557", 2)
    centered_lines(d, (645, 850, 1050, 1015), ["Coordinator Standby", "descriptor journal", "不复制 KV payload"], [25, 21, 20])
    arrow(d, (550, 932), (645, 932), "#8E3557", 5)
    label(d, (598, 900), "metadata", "#78304D", 19, bold=True)

    # Decode profiles
    rounded_box(d, (1350, 470, 2255, 585), "#FFFFFF", "#607D8B", 2)
    centered_lines(d, (1350, 470, 2255, 585), ["Decode Profile Selector", "TP8 / EP8 保持基线几何"], [27, 22])
    rounded_box(d, (1350, 625, 1755, 795), "#FFFFFF", "#315C8A", 2)
    centered_lines(d, (1350, 625, 1755, 795), ["A-Control", "普通 Decode", "稳定 TPOT 对照"], [26, 22, 20], ["#264F78", "#17212B", "#546E7A"])
    rounded_box(d, (1850, 625, 2255, 795), "#F0ECF7", "#76559A", 2)
    centered_lines(d, (1850, 625, 2255, 795), ["C4", "MTP / EAGLE", "长输出独立 cohort"], [26, 23, 20], ["#5B3B7C", "#17212B", "#546E7A"])
    rounded_box(d, (1350, 850, 1755, 1015), "#FFFFFF", "#8E3557", 2)
    centered_lines(d, (1350, 850, 1755, 1015), ["Coordinator Primary", "目标页 / completion", "epoch + fencing token"], [25, 20, 20])
    rounded_box(d, (1850, 850, 2255, 1015), "#F7E8ED", "#8E3557", 2)
    centered_lines(d, (1850, 850, 2255, 1015), ["Coordinator Standby", "descriptor journal", "不透明恢复 inflight"], [25, 20, 20])
    arrow(d, (1755, 932), (1850, 932), "#8E3557", 5)
    label(d, (1802, 900), "metadata", "#78304D", 19, bold=True)

    # Selector and gateway paths
    arrow(d, (820, 285), (598, 365), "#455A64", 5)
    arrow(d, (1580, 285), (1802, 365), "#455A64", 5)
    arrow(d, (598, 585), (348, 625), "#00796B", 5)
    arrow(d, (598, 585), (848, 625), "#C17C00", 5)
    arrow(d, (1802, 585), (1552, 625), "#315C8A", 5)
    arrow(d, (1802, 585), (2052, 625), "#76559A", 5)

    # PD data path
    arrow(d, (1050, 735), (1350, 735), "#D1495B", 9, 24)
    label(d, (1200, 686), "P→D KV", "#B12F43", 25, bold=True)
    label(d, (1200, 785), "TP4×CP2 → TP8 时需独立 reshape gate", "#B12F43", 20)

    # Storage and authority
    rounded_box(d, (230, 1160, 2170, 1360), "#FFFFFF", "#C17C00", 4, 20)
    centered_lines(
        d,
        (230, 1160, 2170, 1360),
        ["存储节点：Mooncake L3 + Epoch Authority", "L3：Master / Store DRAM / NVMe（fail-open）", "Authority：epoch / lease owner / fencing token（只参与续租与 takeover）"],
        [30, 23, 22],
        ["#8A5900", "#00796B", "#8E3557"],
    )
    arrow(d, (348, 1015), (700, 1160), "#C17C00", 5)
    arrow(d, (1552, 1015), (1700, 1160), "#C17C00", 5)
    arrow(d, (848, 1015), (1050, 1160), "#8E3557", 5)
    arrow(d, (2052, 1015), (1350, 1160), "#8E3557", 5)
    label(d, (1200, 1115), "L3 数据低优先级 · takeover 必须新 epoch", "#8A5900", 22, bold=True)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, dpi=(200, 200))


def build_c_experiment_gates(path: Path) -> None:
    img = Image.new("RGB", (2400, 1400), "#F7F9FB")
    d = ImageDraw.Draw(img)
    label(d, (1200, 58), "方案 C：独立实验线与晋级闸门", "#17212B", 42, bold=True)
    label(d, (1200, 108), "单变量证据优先 · 失败回 A-Control · 禁止未验证叠加", "#546E7A", 25)

    rounded_box(d, (700, 160, 1700, 300), "#EAF4F2", "#00796B", 4)
    centered_lines(d, (700, 160, 1700, 300), ["方案 A 控制组", "TP8/EP8 · bounded PD · cache bypass · fail-open L3"], [31, 23], ["#005B50", "#37474F"])

    lanes = [
        ("C1 Coordinator HA", "进程级 RTO", "无双主 / 新 epoch / 可回滚", "#F7E8ED", "#8E3557"),
        ("C2 TP+CP", "超长 Prompt TTFT", "HBM fit / reshape 后仍净收益", "#FFF4E8", "#C17C00"),
        ("C3 Sparse / FP8", "Prefill 计算与 HBM", "正确性非劣 / fallback 可见", "#EAF4F2", "#00796B"),
        ("C4 MTP / EAGLE", "长输出 TPOT", "acceptance / HBM / p99 均过门槛", "#F0ECF7", "#76559A"),
        ("C5 Integrity", "ordering 与错配证据", "metadata 常开 / full 成本已知", "#EEF3FA", "#315C8A"),
    ]
    x_positions = [90, 555, 1020, 1485, 1950]
    box_w = 360
    for x, (name, target, gate, fill, color) in zip(x_positions, lanes):
        rounded_box(d, (x, 430, x + box_w, 625), fill, color, 3)
        centered_lines(d, (x, 430, x + box_w, 625), [name, target, "Feature flag 独立"], [25, 21, 19], [color, "#37474F", "#546E7A"])
        arrow(d, (1200, 300), (x + box_w // 2, 430), color, 5)
        rounded_box(d, (x, 740, x + box_w, 980), "#FFFFFF", color, 3)
        centered_lines(d, (x, 740, x + box_w, 980), ["单项 Gate", gate, "失败：回 A-Control"], [25, 20, 20], [color, "#37474F", "#B12F43"])
        arrow(d, (x + box_w // 2, 625), (x + box_w // 2, 740), color, 5)

    rounded_box(d, (620, 1130, 1780, 1305), "#FFFFFF", "#D1495B", 4)
    centered_lines(
        d,
        (620, 1130, 1780, 1305),
        ["C6 Converged（最后）", "只组合已单独 Go 的能力 · 完整配置指纹 · 每项仍可独立关闭", "组合故障不可归因或需多组件联动止血：No-Go"],
        [30, 22, 21],
        ["#B12F43", "#37474F", "#B12F43"],
    )
    for x, (_, _, _, _, color) in zip(x_positions, lanes):
        arrow(d, (x + box_w // 2, 980), (1200, 1130), color, 4)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, dpi=(200, 200))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scheme", choices=["a", "c", "all"], default="all")
    args = parser.parse_args()
    if args.scheme in {"a", "all"}:
        out = ROOT / "scheme-a-bounded-delta"
        build_a_topology(out / "topology.png")
        build_a_state_machine(out / "state-machine.png")
    if args.scheme in {"c", "all"}:
        out = ROOT / "scheme-c-aggressive-experiment"
        build_c_topology(out / "topology.png")
        build_c_experiment_gates(out / "experiment-gates.png")


if __name__ == "__main__":
    main()
