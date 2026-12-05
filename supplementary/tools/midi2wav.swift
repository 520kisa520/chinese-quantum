import Foundation
import AVFoundation

// 用法: midi2wav <in.mid> <out.wav> [program] [bpm] [tailSeconds]
// 说明: 用 macOS 内置 GS DLS 音源离线渲染，逐帧拉取，不依赖 fluidsynth/timidity。
//       渲染时长 = 轨长(拍) / bpm * 60 + tail；末音自然衰减。
let a = CommandLine.arguments
guard a.count >= 3 else {
    FileHandle.standardError.write("usage: midi2wav in.mid out.wav [program] [bpm] [tail]\n".data(using: .utf8)!)
    exit(2)
}
let inURL = URL(fileURLWithPath: a[1])
let outURL = URL(fileURLWithPath: a[2])
let prog = a.count > 3 ? (UInt8(a[3]) ?? 107) : 107
let bpm = a.count > 4 ? (Double(a[4]) ?? 120.0) : 120.0
let tail = a.count > 5 ? (Double(a[5]) ?? 2.0) : 2.0
let sr = 44100.0

func render() throws {
    let engine = AVAudioEngine()
    let sampler = AVAudioUnitSampler()
    engine.attach(sampler)
    engine.connect(sampler, to: engine.mainMixerNode, format: nil)

    let dls = URL(fileURLWithPath: "/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls")
    try sampler.loadSoundBankInstrument(at: dls, program: prog,
                                       bankMSB: UInt8(kAUSampler_DefaultMelodicBankMSB),
                                       bankLSB: UInt8(kAUSampler_DefaultBankLSB))

    let seq = AVAudioSequencer(audioEngine: engine)
    try seq.load(from: inURL, options: [])
    for t in seq.tracks { t.destinationAudioUnit = sampler }

    let fmt = AVAudioFormat(standardFormatWithSampleRate: sr, channels: 2)!
    try engine.enableManualRenderingMode(.offline, format: fmt, maximumFrameCount: 4096)
    try engine.start()
    seq.prepareToPlay()
    try seq.start()

    let beats = seq.tracks.map { $0.lengthInBeats }.max() ?? 16.0
    let musicSec = beats / bpm * 60.0
    let totalFrames = AVAudioFramePosition((musicSec + tail) * sr)

    let settings: [String: Any] = [
        AVFormatIDKey: kAudioFormatLinearPCM,
        AVSampleRateKey: sr,
        AVNumberOfChannelsKey: 1,
        AVLinearPCMBitDepthKey: 16,
        AVLinearPCMIsFloatKey: false,
        AVLinearPCMIsBigEndianKey: false,
    ]
    let mono = AVAudioFormat(standardFormatWithSampleRate: sr, channels: 1)!
    let outFile = try AVAudioFile(forWriting: outURL, settings: settings,
                                  commonFormat: .pcmFormatFloat32, interleaved: false)

    let cap = engine.manualRenderingMaximumFrameCount
    let buf = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: cap)!
    let monoBuf = AVAudioPCMBuffer(pcmFormat: mono, frameCapacity: cap)!
    var frames: AVAudioFramePosition = 0
    while frames < totalFrames {
        let n = try engine.renderOffline(cap, to: buf)
        guard n == .success, buf.frameLength > 0 else { break }
        frames += AVAudioFramePosition(buf.frameLength)
        let L = buf.floatChannelData![0], R = buf.floatChannelData![1]
        let M = monoBuf.floatChannelData![0]
        for i in 0..<Int(buf.frameLength) { M[i] = 0.5 * (L[i] + R[i]) }
        monoBuf.frameLength = buf.frameLength
        try outFile.write(from: monoBuf)
    }
    FileHandle.standardError.write("ok \(String(format: "%.2f", Double(frames) / sr)) s  \(outURL.lastPathComponent)\n".data(using: .utf8)!)
}

try render()
