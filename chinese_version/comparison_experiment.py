#!/usr/bin/env python3
"""
对照实验：多次采样 4 小节旋律，输出 MIDI 与音高轮廓图（演示脚本）。

论文口径说明（重要）：本脚本的 GT 是 `../old music` 中 6 首 MIDI 的 16 音窗，仅用于
快速演示，不是论文表3/表5 的真实参照。论文的 873 个 16 音窗来自 30 首 MusicXML 语料，
留一曲交叉验证与全部统计量由 reproduce/ 下的脚本生成：
    python reproduce/lopo_zheng.py            # 表3（873 窗，30 折 × 50 条）
    python reproduce/diag_lsi_ablation.py     # 表4（消融，全量语料 × 1000 条）
    python reproduce/diversity_zheng.py       # 表6（多样性与新颖性）

模型：
1. GT（Ground Truth）：6 首传统曲目的 16 音不重叠窗
2. WPIM（Ours）：本文提出的加权相位干涉模型（相位由单比特干涉单元采样）
3. Native BMA：原生量子基线（4 比特 N=16，r=1），对比对象
4. Rule-based：传统硬规则方法（合法候选等概率抽样，不含风格先验）

指标：
- MCS: 调式重心稳定度（宫音+徵音占比）
- MPN: 基于 W_base 的行内归一化转移偏好（只统计非同音转移，同音重复不计入）
- MIS: 局部音程步幅（Mean Interval Size），非同音相邻音级圆环距离的算术平均，单位半音
"""

import os
import sys
import random
import numpy as np
import pretty_midi
import matplotlib.pyplot as plt
from midiutil import MIDIFile

# 只把本文件所在目录加入搜索路径，保证英文版与中文版各自独立、互不串味
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from WPIM import generate_melody_by_measures, W_base, NOTE_PITCHES, generate_note_durations
from BMA import generate_native_bma_melody
from RuleBased import generate_rule_based_melody


def generate_wpim_melody(length=16):
    """WPIM 生成4小节旋律（带时值信息）"""
    melody, durations = generate_melody_by_measures(num_measures=4)
    return melody, durations


def generate_native_bma_melody_with_durations(length=16):
    """Native BMA 生成4小节旋律（带时值信息）"""
    melody = generate_native_bma_melody(length=length)
    durations = generate_note_durations(total_beats=4.0 * 4.0, num_notes=len(melody))
    return melody, durations


def generate_rule_based_melody_with_durations(length=16):
    """Rule-based 生成4小节旋律（带时值信息）"""
    melody = generate_rule_based_melody(length=length)
    durations = generate_note_durations(total_beats=4.0 * 4.0, num_notes=len(melody))
    return melody, durations

NOTE_NAMES = ["Gong", "Shang", "Jue", "Zhi", "Yu"]
NOTE_PITCHES_ARRAY = np.array(NOTE_PITCHES)
LEGAL_DISTANCES = {0, 2, 3, 4, 5, 7, 9}
D = {(i, j) for i in range(5) for j in range(5) if abs(NOTE_PITCHES_ARRAY[i] - NOTE_PITCHES_ARRAY[j]) in LEGAL_DISTANCES}
LEGAL_STATES = ["000", "001", "010", "011", "100"]
# 真实参照语料：6 首传统曲目（`283-Wbase` 是它们的乐句切片，单片中位仅 3-7 音，不足以构成 16 音窗）
GT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'old music'))
GT_WINDOW = 16          # 每窗音数，与三个生成模型的输出长度一致
PENTATONIC_GAPS = (2, 2, 3, 2)   # 五声音阶（宫商角徵羽）相邻音级间隔


def load_ground_truth_sequences(root=None):
    """把 6 首曲目按各自调性归一化为五声级，再切成不重叠的 16 音窗。

    与旧实现的三点差异：
    1. 不再要求音高恰为 MIDI 60/62/64/67/69 —— 那样会把非 C 宫的曲目整类丢弃（宫音计数归零）；
       改为逐曲推定五声调式后映射到 0-4，等价于把每首曲目转调到 C 宫。
    2. 多轨文件先选出单声部旋律轨（柳青娘为 12 轨合奏）。
    3. 用全部不重叠窗，不做随机重采样 —— 样本量如实报告。
    """
    if root is None:
        root = GT_ROOT
    if not os.path.isdir(root):
        raise RuntimeError(f"GT 语料目录不存在：{root}")

    windows = []
    for filename in sorted(os.listdir(root)):
        if not filename.lower().endswith(('.mid', '.midi')):
            continue
        try:
            pm = pretty_midi.PrettyMIDI(os.path.join(root, filename))
        except Exception:
            continue

        events = _melody_track_events(pm)
        if len(events) < GT_WINDOW:
            continue

        scale = _infer_pentatonic([p for _, p in events])
        if scale is None:
            continue

        degrees = _to_degrees([p for _, p in events], scale)
        degrees = _merge_repeats(degrees)
        for i in range(0, len(degrees) - GT_WINDOW + 1, GT_WINDOW):
            windows.append((degrees[i:i + GT_WINDOW], [1.0] * GT_WINDOW))

    if not windows:
        raise RuntimeError(f"无法加载 GT 曲目：{root} 中未找到有效五声 MIDI 文件")
    return windows


def _melody_track_events(pm):
    """返回单声部旋律的 [(start, pitch)]。

    单轨文件直接用；多轨文件先在「音符数 >= 100 且无同时发声」的轨中取中位音高最高者，
    即音域最高的旋律声部。判据固定，可复现。
    """
    tracks = []
    for inst in pm.instruments:
        notes = sorted(inst.notes, key=lambda n: n.start)
        if len(notes) < 100:
            continue
        onsets = [n.start for n in notes]
        collisions = sum(1 for a, b in zip(onsets, onsets[1:]) if b - a < 0.03)
        median_pitch = float(np.median([n.pitch for n in notes]))
        tracks.append((collisions, -median_pitch, notes))
    if not tracks:
        # 兜底：音符数不足 100 的短曲
        notes = sorted([n for inst in pm.instruments for n in inst.notes], key=lambda n: n.start)
        return [(n.start, n.pitch) for n in notes]
    monophonic = [t for t in tracks if t[0] == 0] or tracks
    monophonic.sort(key=lambda t: (t[0], t[1]))
    return [(n.start, n.pitch) for n in monophonic[0][2]]


def _infer_pentatonic(pitches):
    """由音级类频次推定五声调式，返回自宫音起的 5 个音级类；推不出则返回 None。"""
    if not pitches:
        return None
    counts = np.bincount([p % 12 for p in pitches], minlength=12)
    top = sorted(np.argsort(-counts, kind='stable')[:5].tolist())
    for r in range(5):
        rot = [top[(r + i) % 5] for i in range(5)]
        gaps = tuple((rot[(i + 1) % 5] - rot[i]) % 12 for i in range(4))
        if gaps == PENTATONIC_GAPS:
            return rot
    return None


def _to_degrees(pitches, scale):
    """把音高序列映射为音级（0=宫 … 4=羽），调外音丢弃。"""
    index = {pc: i for i, pc in enumerate(scale)}
    return [index[p % 12] for p in pitches if (p % 12) in index]


def _merge_repeats(degrees):
    """合并连续同音级，避免长音被切分后虚增自转移。"""
    merged = []
    for d in degrees:
        if not merged or merged[-1] != d:
            merged.append(d)
    return merged

random.seed(1234)
np.random.seed(1234)


def calculate_distance(i, j):
    """计算音级i到j的半音距离（与WPIM.py保持一致）"""
    p_i = NOTE_PITCHES_ARRAY[i]
    p_j = NOTE_PITCHES_ARRAY[j]
    return min(abs(p_i - p_j), 12 - abs(p_i - p_j))


def score_mcs(sequence):
    """计算调式重心稳定度：宫音(0)和徵音(3)占总音数比例"""
    if len(sequence) == 0:
        return 0.0
    gong_zhi_count = sum(1 for note in sequence if note in [0, 3])
    return gong_zhi_count / len(sequence) * 100.0


def _non_unison_pairs(sequence):
    """只保留真实音级转移（a != b）。

    W_base 的对角元为 0（连续同音在语料预处理时已合并），因此同音重复既没有
    转移权重可评估，也不构成音程步幅。若把同音计入，MPN 会因 W=0 落进行内
    最小值而被记 0 分、MIS 会被记为 0 半音——这实际上是在惩罚"允许同音反复"
    的动作空间，而不是在测偏好一致性。故 MPN 与 MIS 统一按非同音转移统计。
    """
    return [(a, b) for a, b in zip(sequence, sequence[1:]) if a != b]


def score_mpn(sequence):
    """调式转移偏好度：合法转移在 W_base 行内 min-max 归一化后的均值。"""
    pairs = _non_unison_pairs(sequence)
    if not pairs:
        return 0.0
    values = []
    for a, b in pairs:
        row = W_base[a]
        if row.max() == row.min():
            values.append(0.0)
            continue
        values.append((row[b] - row.min()) / (row.max() - row.min()))
    return float(np.mean(values) * 100.0)


def score_mis(sequence):
    """局部音程步幅（Mean Interval Size）：非同音相邻音级圆环距离的算术平均，单位半音，越低越平滑。"""
    pairs = _non_unison_pairs(sequence)
    if not pairs:
        return 0.0
    return float(np.mean([calculate_distance(a, b) for a, b in pairs]))


def evaluate_sequence(sequence):
    return {
        "MCS": score_mcs(sequence),
        "MPN": score_mpn(sequence),
        "MIS": score_mis(sequence),
    }


def compute_lsi(sequences):
    """长程结构指数（Long-range Structure Index）：二阶条件互信息 I(s_t; s_{t-2} | s_{t-1})，单位 bit/note。

    一阶过程（如 BMA、Rule-based）按定义取 0，因此它同时充当估计偏差的零点校准。
    """
    counts = np.zeros((5, 5, 5))
    for seq in sequences:
        for t in range(2, len(seq)):
            counts[seq[t - 2], seq[t - 1], seq[t]] += 1.0
    total = counts.sum()
    if total <= 0:
        return 0.0
    marg_a = counts.sum(axis=(1, 2)) / total
    marg_b = counts.sum(axis=(0, 2)) / total
    marg_ab = counts.sum(axis=2) / total
    marg_bc = counts.sum(axis=0) / total
    value = 0.0
    for a in range(5):
        for b in range(5):
            if marg_ab[a, b] <= 0 or marg_b[b] <= 0:
                continue
            weight = marg_ab[a, b] / marg_b[b]
            for c in range(5):
                p_abc = counts[a, b, c] / total
                if p_abc <= 0:
                    continue
                value += p_abc * np.log2(p_abc * marg_b[b] / (marg_ab[a, b] * marg_bc[b, c]))
    return float(value)


def sample_ground_truth_sequences(count=None):
    """返回全部不重叠 16 音窗。

    不做随机重采样：样本量即真实窗数，避免「n=100」这类与数据规模不符的表述。
    count 参数仅为向后兼容保留。
    """
    sequences = load_ground_truth_sequences()
    return sequences[:count] if count else sequences


def choose_representative_sequence(sequences):
    """按 MPN 升序取下中位数样本（300 条 → 升序第 150 条）。

    MPN 度量相邻转移贴合 W_base 语料先验的程度，是 WPIM「转移权重 × 相位」中
    转移偏好那一半的直接读数；以此选代表，遵守算法的生成逻辑。与 README
    「median sample by MPN (item 150 of 300)」及正文一致。
    """
    order = sorted(range(len(sequences)), key=lambda i: score_mpn(sequences[i]))
    return sequences[order[(len(order) - 1) // 2]]


def evaluate_ground_truth(count=None):
    sequences = [seq for seq, _ in sample_ground_truth_sequences(count)]
    summary = aggregate_results([evaluate_sequence(seq) for seq in sequences])
    summary["n"] = len(sequences)
    summary["LSI"] = compute_lsi(sequences)
    return summary


def generate_model_samples(generator, count=100, length=16, **kwargs):
    """生成模型样本，支持返回 (sequence, durations) 或仅 sequence"""
    sequences = []
    all_durations = []
    for _ in range(count):
        result = generator(length=length, **kwargs)
        if isinstance(result, tuple):
            seq, durations = result
            # 确保总拍数为4小节（16拍）
            # 重新分配时值，确保每小节4拍
            total = sum(d for d in durations if d > 0)
            if abs(total - 16.0) > 0.01:
                # 按比例缩放正时值，确保总拍数为16
                scale = 16.0 / total
                durations = [d * scale if d > 0 else d for d in durations]
            sequences.append(seq)
            all_durations.append(durations)
        else:
            sequences.append(result)
            all_durations.append(None)
    
    metrics = [evaluate_sequence(seq) for seq in sequences]
    summary = aggregate_results(metrics)
    representative_seq = choose_representative_sequence(sequences)
    # 找到代表序列的索引
    representative_idx = sequences.index(representative_seq)
    representative_durations = all_durations[representative_idx]
    return summary, representative_seq, representative_durations


def format_melody_example(sequence):
    groups = [" ".join(str(x) for x in sequence[i:i+4]) for i in range(0, len(sequence), 4)]
    return " | ".join(groups)


def export_midi(filename, sequence, durations=None):
    """导出MIDI文件，支持时值和休止符"""
    midi = MIDIFile(1)
    midi.addTempo(0, 0, 120)
    
    time_offset = 0.0
    for i, p in enumerate(sequence):
        dur = durations[i] if durations is not None else 1.0
        # 休止符用负值表示，不添加音符
        if dur > 0:
            midi.addNote(0, 0, NOTE_PITCHES[p], time_offset, dur, 100)
        time_offset += dur
    
    with open(filename, "wb") as f:
        midi.writeFile(f)
    return filename


def plot_pitch_contours(sequences, labels, filename="pitch_contours.png"):
    plt.figure(figsize=(10, 4))
    for seq, label in zip(sequences, labels):
        plt.plot(range(len(seq)), seq, marker='o', markersize=4, label=label)
    plt.yticks(range(5), NOTE_NAMES)
    plt.xlabel("Note position")
    plt.ylabel("Pitch degree")
    plt.title("Pitch contour comparison (16-note melodies)")
    plt.grid(True, linestyle=':', alpha=0.6)
    plt.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig(filename, dpi=300)
    plt.close()
    return filename


def save_example_outputs(results, output_dir="example_outputs"):
    os.makedirs(output_dir, exist_ok=True)
    print("\n=== 示例旋律文本 ===")
    examples = []
    for name, item in results.items():
        if name == "GT (Ground Truth)":
            seq = item["example"]
            durs = item["durations"]
        else:
            seq = item["example"]
            durs = item["durations"]
        examples.append((name, seq, durs))
        print(f"{name}: {format_melody_example(seq)}")

    print("\n=== 导出 MIDI 示例 ===")
    midi_files = []
    for name, seq, durs in examples:
        filename = os.path.join(output_dir, f"{name.replace(' ', '_').replace('(', '').replace(')', '')}_example.mid")
        export_midi(filename, seq, durations=durs)
        midi_files.append(filename)
        print(f"已导出：{filename}")

    contour_file = os.path.join(output_dir, "pitch_contour_comparison.png")
    plot_pitch_contours([seq for _, seq, _ in examples], [name for name, _, _ in examples], filename=contour_file)
    print(f"已生成音高轮廓图：{contour_file}")
    return midi_files, contour_file


def aggregate_results(metrics_list):
    summary = {}
    for metric in ["MCS", "MPN", "MIS"]:
        values = [item[metric] for item in metrics_list]
        summary[metric] = {
            "mean": float(np.mean(values)),
            "std": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
            "min": float(np.min(values)),
            "max": float(np.max(values)),
        }
    return summary


def run_model_experiment(generator, count=100, length=16, **kwargs):
    metrics_list = []
    for _ in range(count):
        seq = generator(length=length, **kwargs)
        metrics_list.append(evaluate_sequence(seq))
    return aggregate_results(metrics_list)


def format_summary(name, stats):
    return (
        f"{name:<18} "
        f"MCS={stats['MCS']['mean']:.2f}%±{stats['MCS']['std']:.2f} "
        f"MPN={stats['MPN']['mean']:.2f}%±{stats['MPN']['std']:.2f} "
        f"MIS={stats['MIS']['mean']:.2f}±{stats['MIS']['std']:.2f}"
    )


def main():
    print("=" * 88)
    print("四模型、三指标对比演示（每模型 300 次 4 小节采样；论文表3 为 30 折 × 50 条）")
    print("=" * 88)
    print("真实参照：演示用 6 首 MIDI 的 16 音不重叠窗（非论文的 873 窗口径，见文件头说明）。\n")

    count = 300
    results = {}
    print("正在运行：GT (Ground Truth)")
    gt_data = sample_ground_truth_sequences()
    gt_sequences = [seq for seq, _ in gt_data]
    gt_durations = [durs for _, durs in gt_data]
    gt_summary = aggregate_results([evaluate_sequence(seq) for seq in gt_sequences])
    results["GT (Ground Truth)"] = {
        "summary": gt_summary,
        "example": choose_representative_sequence(gt_sequences),
        "durations": gt_durations[gt_sequences.index(choose_representative_sequence(gt_sequences))],
    }
    print(f"  有效窗数 n={len(gt_sequences)}，LSI={compute_lsi(gt_sequences):.4f} bit/note")

    models = [
        ("WPIM (Ours)", generate_wpim_melody, {}),
        ("Native BMA", generate_native_bma_melody_with_durations, {}),
        ("Rule-based", generate_rule_based_melody_with_durations, {}),
    ]

    for name, generator, kwargs in models:
        print(f"正在运行：{name}")
        summary, representative, representative_durations = generate_model_samples(generator, count=count, **kwargs)
        results[name] = {
            "summary": summary,
            "example": representative,
            "durations": representative_durations,
        }

    print("\n=== 结果汇总 ===")
    for name, item in results.items():
        print(format_summary(name, item["summary"]))

    print("\n=== 相对真实参照的偏差（绝对值，越小越接近真实音乐）===")
    for name, item in results.items():
        stats = item["summary"]
        diff = {metric: stats[metric]["mean"] - gt_summary[metric]["mean"] for metric in ("MCS", "MPN", "MIS")}
        print(
            f"{name:<18} "
            f"ΔMCS={diff['MCS']:+7.2f} "
            f"ΔMPN={diff['MPN']:+7.2f} "
            f"ΔMIS={diff['MIS']:+7.2f}"
        )

    save_example_outputs(results)

    print("\n说明：")
    print("- MCS = 调式重心稳定度(宫音+徵音占比)，参照值取自真实曲目实测，不再使用外部基准常数")
    print("- MPN = 基于 W_base 的行内归一化转移偏好（只计非同音转移），取值 0-100%")
    print("- MIS = 局部音程步幅(非同音相邻音级圆环距离均值)，单位半音，越低越平滑")
    print("- LSI = 二阶条件互信息 I(s_t;s_{t-2}|s_{t-1})，见 compute_lsi，一阶过程恒为 0")


if __name__ == '__main__':
    main()
