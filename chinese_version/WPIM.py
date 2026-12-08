 
"""
WPIM模型五声音阶旋律生成 - 论文验证版

基于加权相位干涉模型（Weighted Phase Interference Model, WPIM）
"""

import json
import numpy as np
from pathlib import Path
from midiutil import MIDIFile

# 量子线路一律由国盾官方 SDK cqlib 直接构建并导出 QCIS 指令，不经 Qiskit 构建或编译。
# 运行环境：python 3.10，依赖见 requirements.txt（cqlib / numpy / matplotlib / pretty_midi / midiutil）。


LEGAL_STATES = ["000", "001", "010", "011", "100"]
NOTE_NAMES = ["宫", "商", "角", "徵", "羽"]
NOTE_PITCHES = [60, 62, 64, 67, 69]

NOTE_PITCHES_ARRAY = np.array(NOTE_PITCHES)

def calculate_distance(i, j):
    """计算音级i到j的半音距离"""
    p_i = NOTE_PITCHES_ARRAY[i]
    p_j = NOTE_PITCHES_ARRAY[j]
    return min(abs(p_i - p_j), 12 - abs(p_i - p_j))

LEGAL_DISTANCES = {0, 2, 3, 4, 5, 7, 9}
D = {(i, j) for i in range(5) for j in range(5) if calculate_distance(i, j) in LEGAL_DISTANCES}

STEP_PREFERENCE = {
    0: 1.0,
    2: 1.3,
    3: 1.2,
    4: 1.0,
    5: 0.8,
    7: 0.6,
    9: 0.4,
}

NOTE_DURATION_PROBS = {
    0.25: 0.20,
    0.5:  0.35,
    1.0:  0.25,
    2.0:  0.12,
    4.0:  0.03,
    -1.0: 0.05,
}

# 转移频次矩阵。默认从同目录 w_base.json 加载 30 首古筝曲语料（MusicXML，调号切段 +
# 偏音过滤 + 同音合并，共 13951 次转移），生成脚本见 reproduce/zheng_wbase.py；
# 若 json 缺失则回退下方六首旧口径。对角线为 0 是因为合并同音级后连续自转移被归并为
# 一次持续，并非人为置零。
def _load_w_base_counts():
    try:
        p = Path(__file__).resolve().parent / "w_base.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        return np.array(data["counts"], dtype=float), int(data.get("total_transitions", 0))
    except Exception as exc:
        # 静默回退会让复现者得到与稿件不符的数字，故必须显式告警。
        import sys as _sys
        print(f"[WARN] w_base.json 加载失败（{exc}）；已回退六首旧口径（1940 次转移）。"
              "该口径与表3/表4 不符，仅供调试，结果不可用于论文。",
              file=_sys.stderr)
        legacy = np.array([
            [  0,  75,  55,  50, 210],
            [173,   0, 117,  33,  23],
            [ 39, 190,   0, 137,  14],
            [ 60,  62, 186,   0, 134],
            [120,  19,  20, 223,   0],
        ])
        return legacy, 1940

W_BASE_COUNTS, W_BASE_TOTAL_TRANSITIONS = _load_w_base_counts()

W_base = W_BASE_COUNTS / W_BASE_COUNTS.sum(axis=1, keepdims=True)

# 相位编码口径（论文 4.1.4 及表3、表4 的报告口径 = 'bounded'）：
# φ = π(1−W/Wmax) ∈ [0,π]，使 M = 1+cos(φ−Φ) 与偏好 W 保序正相关。
# 'raw' = 2πW 为早期方案，值域跨 π，cos 在高偏好项上翻转，不用于论文报告的任何数字。
PHI_MODE = "bounded"
# 末音强制归宫开关（True = 结束落在宫音）。论文口径为 False：末音由式(19) 的分布自然给出。
# True 会人为抬高 MCS 约 +3.8 个百分点，仅用于旧版对照，不用于任何报告数字。
FORCE_LAST_GONG = False

def set_phi_matrix(W):
    """按当前 PHI_MODE 计算相位矩阵。"""
    if PHI_MODE == "bounded":
        wmax = float(W.max())
        return np.pi * (1.0 - W / wmax) if wmax > 0 else np.zeros_like(W)
    return 2 * np.pi * W


# 模块级默认相位矩阵必须与 PHI_MODE 一致，否则直接调用 generate_* 会用到错口径。
phi_matrix = set_phi_matrix(W_base)

def add_phase_flip(qc, code):
    """标记某一合法态的相位（QCIS 原生门：X / H / CCX 均在平台侧落到基础门）。"""
    flip_bits = [i for i, bit in enumerate(code[::-1]) if bit == '0']
    for q in flip_bits:
        qc.x(q)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    for q in flip_bits:
        qc.x(q)
    return qc

def grover_oracle(qc, codes):
    for code in codes:
        add_phase_flip(qc, code)
    return qc

def grover_diffusion(qc):
    for q in range(3):
        qc.h(q)
    for q in range(3):
        qc.x(q)
    qc.h(2)
    qc.ccx(0, 1, 2)
    qc.h(2)
    for q in range(3):
        qc.x(q)
    for q in range(3):
        qc.h(q)
    return qc

def build_grover_circuit(iterations: int = 0):
    """用国盾 cqlib 直接构建二值 Grover 先验线路，对象即 QCIS 指令序列。

    默认 iterations=0：按式(6)，N=8、T=5 时最优迭代数 i=⌊0.993⌋=0，线路退化为
    H^{⊗3} 制备的均匀叠加态——这正是 3.1.3 节「结构先验不承载风格信息」的线路体现。
    传入 iterations>0 仅用于复现 r=0…7 的扫描诊断，不用于生成路径。
    """
    from cqlib import Circuit

    qc = Circuit(3)
    for q in range(3):
        qc.h(q)
    for _ in range(int(iterations)):
        grover_oracle(qc, LEGAL_STATES)
        grover_diffusion(qc)
    return qc


# Grover 采样的随机源。仿真器默认每次用系统熵播种，会让同一脚本每次跑出不同的 P_struc，
# 从而破坏端到端可复现性；这里改为固定种子的独立 RNG，既能保留逐条旋律的采样抖动，
# 又保证给定脚本与种子时结果完全一致。
_GROVER_RNG = np.random.default_rng(2026)


def reset_grover_rng(seed: int = 2026) -> None:
    """重置 Grover 采样随机源，便于外部实验指定种子。"""
    global _GROVER_RNG
    _GROVER_RNG = np.random.default_rng(seed)


def run_global_grover(shots=1024):
    """全局结构先验的采样入口：国盾 QCIS 通道（cqlib），不经 Qiskit。

    线路由 build_grover_circuit() 以 cqlib 构建，导出 QCIS 指令后交 cqlib 的
    本地全振幅仿真器采样；返回键格式与既有实验脚本一致（3 位二进制串）。
    """
    from cqlib.simulator import StatevectorSimulator

    qc = build_grover_circuit()
    qc.measure([0, 1, 2])
    seed = int(_GROVER_RNG.integers(0, 2 ** 31 - 1))
    cnt = StatevectorSimulator(qc).sample(shots=shots, rng_seed=seed)
    if isinstance(cnt, np.ndarray):          # 部分版本返回键列表，每键计 1 次
        cnt = {str(k): 1 for k in cnt}
    out = {}
    for k, v in cnt.items():
        key = format(int(str(k).replace(" ", ""), 2), "03b")
        out[key] = out.get(key, 0) + v
    return out


# 兼容旧名
run_global_grover_qcis = run_global_grover
build_grover_circuit_qcis = build_grover_circuit


def export_grover_circuit_for_composer():
    """导出 Grover 先验线路的 QCIS 指令，可直接粘贴到国盾量子云「代码模式」提交。"""
    qcis_str = build_grover_circuit().qcis
    print("Grover电路 QCIS 指令（可直接提交国盾量子云「代码模式」）：")
    print(qcis_str)
    return qcis_str

def export_grover_circuit_diagram(filename: str = "grover_circuit.txt", fold: int = 10) -> str:
    """导出线路图（QCIS 指令文本；如需 PNG 可用 cqlib 的 draw）。"""
    qc = build_grover_circuit()
    path = filename.replace(".png", ".txt") if filename.endswith(".png") else filename
    try:
        text = qc.draw()
    except Exception:
        text = qc.qcis
    with open(path, "w", encoding="utf-8") as f:
        f.write(str(text))
    print(f"线路图已导出: {path}")
    return path

def generate_note_durations(total_beats: float, num_notes: int) -> list[float]:
    """生成符合中国五声旋律特征的时值序列，确保总拍数准确"""
    durations = []
    beats_per_measure = 4.0
    measures = int(total_beats / beats_per_measure)
    
    # 为每个小节生成时值（先填满正时值，再添加休止符）
    for m in range(measures):
        measure_beats = 0.0
        measure_durations = []
        
        # 先填满小节的正时值
        while measure_beats < beats_per_measure:
            remaining = beats_per_measure - measure_beats
            
            # 如果剩余很小，用最后一个音符填满
            if remaining < 0.125:
                if len(measure_durations) == 0 or measure_durations[-1] >= 0:
                    measure_durations.append(remaining)
                break
            
            r = np.random.random()
            
            # 决定时值（只考虑正时值）
            if remaining >= 2.0 and r < 0.08:
                duration = 2.0
            elif remaining >= 1.5 and 0.08 <= r < 0.15:
                duration = 1.5
            elif remaining >= 1.0 and 0.15 <= r < 0.35:
                duration = 1.0
            elif remaining >= 0.75 and 0.35 <= r < 0.45:
                duration = 0.75
            elif remaining >= 0.5 and 0.45 <= r < 0.65:
                duration = 0.5
            elif remaining >= 0.375 and 0.65 <= r < 0.75:
                duration = 0.375
            elif remaining >= 0.25 and 0.75 <= r < 0.85:
                duration = 0.25
            elif remaining >= 0.25 and 0.85 <= r < 0.95:
                duration = 0.125  # 32分音符
            else:
                duration = 0.5
            
            if duration > remaining:
                duration = remaining
            
            measure_durations.append(duration)
            measure_beats += duration
        
        durations.extend(measure_durations)
        
        # 小节填满后，添加休止符（不占用小节拍数）
        while len(measure_durations) < 5:  # 每小节最多5个音符（含休止符）
            r = np.random.random()
            if r < 0.1:  # 10%概率添加休止符
                durations.append(-1.0)
            else:
                break
    
    # 确保总拍数准确：重新调整时值
    current_total = sum(d for d in durations if d > 0)
    if abs(current_total - total_beats) > 0.01:
        # 按比例缩放正时值
        scale = total_beats / current_total
        durations = [d * scale if d > 0 else d for d in durations]
    
    # 如果音符数过多，截断（优先保留正时值）
    if len(durations) > num_notes:
        # 先保留所有正时值
        positive = [d for d in durations if d > 0]
        rest = [d for d in durations if d < 0]
        
        # 如果正时值数量超过num_notes，需要合并
        if len(positive) > num_notes:
            # 简单合并：每两个音符合并
            while len(positive) > num_notes:
                new_positive = []
                for i in range(0, len(positive) - 1, 2):
                    new_positive.append(positive[i] + positive[i + 1])
                if len(positive) % 2 == 1:
                    new_positive.append(positive[-1])
                positive = new_positive
        
        durations = positive + rest[:num_notes - len(positive)]
    
    # 如果音符数不足，添加休止符
    while len(durations) < num_notes:
        durations.append(-1.0)
    
    # 最终校准：上面的补休止符会改变总拍数，此处把正时值按比例缩放到恰好 total_beats
    pos_total = sum(d for d in durations if d > 0)
    if pos_total > 0 and abs(pos_total - total_beats) > 1e-6:
        scale = total_beats / pos_total
        durations = [d * scale if d > 0 else d for d in durations]
    
    return durations


# 量子干涉单元的采样次数：散粒噪声幅度与 1/√shots 成正比，默认 1024 与既有 Grover 口径一致。
INTERFERENCE_SHOTS = 1024

# 干涉单元随机源（固定种子，保证给定脚本与种子时结果完全一致）
_INTERFERENCE_RNG = np.random.default_rng(2026)


def reset_interference_rng(seed: int = 2026) -> None:
    """重置干涉单元随机源。

    注意：论文中的全部结果都依赖该随机源「在单次运行中按固定顺序连续推进」。
    若在生成循环内部调用本函数（例如每折重置），干涉采样序列会被改写，
    表3/表4/表6 与补充材料的 12 条样本都将不再复现——本函数只应在
    单次运行开始前调用一次，或在独立核验脚本中使用。
    """
    global _INTERFERENCE_RNG
    _INTERFERENCE_RNG = np.random.default_rng(seed)


def interference_unit(theta, shots=None):
    """单比特 Mach-Zehnder 干涉仪：|0⟩ -> H -> RZ(θ) -> H -> 测量，返回 M = 2·P(|0⟩)。

    理想无噪声下 M = 1 + cos(θ)，即 WPIM 相位调制项；此处由量子干涉采样得到，
    散粒噪声随 1/√shots 衰减。这是「量子辅助生成」的量子贡献落点：相位调制层
    由量子干涉线路原生实现，而非经典 cos 后处理。
    """
    from cqlib import Circuit
    from cqlib.simulator import StatevectorSimulator

    if shots is None:
        shots = INTERFERENCE_SHOTS
    qc = Circuit(1)
    qc.h(0)
    qc.rz(0, float(theta))
    qc.h(0)
    qc.measure([0])
    seed = int(_INTERFERENCE_RNG.integers(0, 2 ** 31 - 1))
    cnt = StatevectorSimulator(qc).sample(shots=shots, rng_seed=seed)
    p0 = cnt.get("0", 0) / shots
    return 2.0 * p0


def generate_melody_by_measures(num_measures: int = 4) -> tuple[list[int], list[float]]:
    """
    按小节生成五声调式旋律（每小节4拍）。
    """
    total_beats = num_measures * 4.0
    
    S = [0]
    Phi_t = 0.0
    
    # 量子辅助生成口径：结构先验 P_struc 因二值 Grover 在 T=5 > N/2=4 时按式(6) 最优迭代数 r=0，
    # 退化为均匀分布，在逐音归一化中被约去、对生成零影响，故已从生成路径移除（回应审稿意见 #5）。
    # 量子贡献唯一落在相位调制层：M_t_k = 1 + cos(φ_k − Φ_t) 由单比特干涉单元原生采样得到。
    
    beats_used = 0.0
    # S 已含起始音宫音，故循环只需再追加 total_beats-1 个音，总音数恰为 16
    while beats_used < total_beats - 1.0:
        current_pitch_index = S[-1]
        
        C_t = [j for j in range(5) if (current_pitch_index, j) in D]
        if not C_t:
            C_t = [current_pitch_index]
        
        scores = []
        for k in C_t:
            M_t_k = interference_unit(phi_matrix[current_pitch_index][k] - Phi_t)
            step_dist = calculate_distance(current_pitch_index, k)
            step_weight = STEP_PREFERENCE.get(step_dist, 1.0)
            
            score = W_base[current_pitch_index][k] * M_t_k * step_weight

            # 注意：W_base 的对角线因统计阶段合并连续同音恒为 0，故同音重复的得分本就为 0，
            # 生成不会产生同音反复（与 3.2.2 节的说明一致），此处无需再额外抑制。
            scores.append(score)
        
        scores = np.array(scores, dtype=float)
        if scores.sum() <= 0:
            probs = np.ones_like(scores) / len(scores)
        else:
            probs = scores / scores.sum()
        
        next_pitch_index = int(np.random.choice(C_t, p=probs))
        S.append(next_pitch_index)
        
        beats_used += 1.0
        Phi_t = (Phi_t + phi_matrix[S[-2]][next_pitch_index]) % (2 * np.pi)
    
    # 确保最后一个音符是宫音（结束在主音）
    if FORCE_LAST_GONG and S[-1] != 0:
        S[-1] = 0
    
    # 重新生成时值，确保总拍数为4小节
    durations = generate_note_durations(total_beats, len(S))
    
    return S, durations

def main(export_circuit: bool = False, export_diagram: bool = False):
    print("=" * 80)
    print("WPIM模型五声音阶旋律生成 - 论文验证版")
    print("=" * 80)
    print("\n【系统信息】")
    print("  基于加权相位干涉模型（Weighted Phase Interference Model, WPIM）")
    print("  量子贡献落在相位调制层：单比特干涉单元 |0>→H→RZ(θ)→H→M，M=2·P(|0>)")
    print("  二值 Grover 结构先验按 3.1.3 节已从生成路径移除（r=0，零放大）")
    print("  五声音阶：宫(0)、商(1)、角(2)、徵(3)、羽(4)")
    
    if export_circuit:
        export_grover_circuit_for_composer()

    if export_diagram:
        export_grover_circuit_diagram(filename="grover_circuit.png", fold=10)
    
    num_measures = 4
    print(f"\n【生成参数】")
    print(f"  小节数: {num_measures} 小节（每小节4拍）")
    print(f"  总拍数: {num_measures * 4} 拍")
    print(f"  相位编码: φ = π(1−W/Wmax)，PHI_MODE={PHI_MODE}")
    print(f"  末音强制归宫: {'是' if FORCE_LAST_GONG else '否（由式(19) 自然给出）'}")
    print(f"  干涉单元采样: {INTERFERENCE_SHOTS} shots/候选")
    
    positions, durations = generate_melody_by_measures(num_measures)
    
    print(f"\n【生成结果】")
    print(f"  旋律音符序列:")
    print(f"    {' '.join(NOTE_NAMES[p] for p in positions)}")
    print(f"  音级索引序列:")
    print(f"    {positions}")
    print(f"  小节数: {len(positions) // 4 + (1 if len(positions) % 4 > 0 else 0)} 小节")
    
    print(f"\n【时值分布】")
    duration_counts = {}
    for d in durations:
        duration_counts[d] = duration_counts.get(d, 0) + 1
    print(f"  时值统计:")
    for dur in sorted(duration_counts.keys()):
        count = duration_counts[dur]
        pct = count / len(durations) * 100
        dur_name = "休止符" if dur < 0 else f"{dur:.2f} 拍"
        print(f"    {dur_name:12s}: {count:2d} 个 ({pct:5.1f}%)")
    
    midi = MIDIFile(1)
    midi.addTempo(0, 0, 120)
    time_offset = 0.0
    for i, (p, dur) in enumerate(zip(positions, durations)):
        if dur > 0:
            midi.addNote(0, 0, NOTE_PITCHES[p], time_offset, dur, 100)
        time_offset += dur
    with open("pentatonic_melody.mid", "wb") as f:
        midi.writeFile(f)
    print(f"\n【文件输出】")
    print(f"  ✓ MIDI文件已保存: pentatonic_melody.mid")
    print(f"  ✓ 总时长: {sum(durations):.2f} 拍 (约 {sum(durations)/2:.1f} 秒 @ 120BPM)")

    valid_count = sum(1 for i in range(len(positions)-1)
                      if calculate_distance(positions[i], positions[i+1]) in LEGAL_DISTANCES)

    print(f"\n【音乐分析】")
    print(f"  旋律音符数: {len(positions)}")
    print(f"  合法步移数: {valid_count}/{len(positions)-1}")
    print(f"  合法步移占比: {valid_count/(len(positions)-1)*100:.1f}%")
    
    step_distances = [calculate_distance(positions[i], positions[i+1]) for i in range(len(positions)-1)]
    print(f"\n【步移特征分析】")
    print(f"  步移距离分布:")
    for dist in sorted(LEGAL_DISTANCES):
        count = step_distances.count(dist)
        if count > 0:
            pct = count / len(step_distances) * 100
            desc = "同音" if dist == 0 else "小跳" if dist <= 3 else "大跳" if dist >= 7 else "中跳"
            print(f"    {dist:2d} 半音 ({desc:6s}): {count:2d} 次 ({pct:5.1f}%)")
    
    last_4 = positions[-4:]
    print(f"\n【终止式分析】")
    print(f"  最后4音: {' '.join(NOTE_NAMES[p] for p in last_4)}")
    if positions[-1] == 0:
        print(f"  ✓ 结束在宫音（主音），形成完满终止")
    else:
        print(f"  ⚠ 未结束在宫音")
    
    print("=" * 80)

if __name__ == "__main__":
    main(export_circuit=False, export_diagram=False)
