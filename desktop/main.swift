// Agate's local macOS front end. All checks and changes are made by desktop.py.
import SwiftUI
import AppKit

struct Mod: Decodable, Identifiable {
    let id, name, detail, action, token: String
    let version, original: String?
    var restoring: Bool { action == "restore" }
}

struct Reply: Decodable {
    let items: [Mod]
    let page: Int?
    let more: Bool?
    let message, warning, error, platform, archive: String?
}

func request(_ arguments: [String]) throws -> Reply {
    let process = Process()
    let core = Bundle.main.resourceURL!.appendingPathComponent("desktop.py")
    process.executableURL = Bundle.main.resourceURL!.appendingPathComponent("runtime/bin/python3.14")
    process.arguments = ["-I","-S","-B",core.path] + arguments
    let output = Pipe()
    process.standardOutput = output
    try process.run()
    let data = output.fileHandleForReading.readDataToEndOfFile()
    process.waitUntilExit()
    return try JSONDecoder().decode(Reply.self, from: data)
}

@MainActor final class Manager: ObservableObject {
    @Published var rows: [Mod] = []
    @Published var busy = false
    @Published var cpu = "Mac"
    @Published var query = ""
    var filtered: [Mod] {
        rows.filter { query.isEmpty || $0.name.localizedCaseInsensitiveContains(query) || $0.id.localizedCaseInsensitiveContains(query) }
    }
    @Published var blocked = ""
    @Published var note = ""
    @Published var warning = ""

    func load(_ mod: Mod? = nil) {
        guard !busy else { return }
        busy = true
        note = ""
        warning = ""
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let result = try mod.map { try request([$0.action, $0.id, $0.token]) }
                let list = try request(["status"])
                DispatchQueue.main.async {
                    self.cpu = list.platform == "mac-intel" ? "Intel Mac" : "Apple Silicon"
                    self.rows = list.items
                    self.blocked = list.message ?? ""
                    self.note = result?.message ?? ""
                    self.warning = [result?.error, list.error, list.warning].compactMap { $0 }.joined(separator: "\n")
                    self.busy = false
                }
            } catch {
                DispatchQueue.main.async {
                    self.rows = []
                    self.warning = "처리 결과를 확인할 수 없습니다. 게임을 실행하기 전에 새로고침하세요. " + error.localizedDescription
                    self.busy = false
                }
            }
        }
    }

    func runTool(_ args: [String]){
        guard !busy else { return }
        busy=true;warning="";note=""
        DispatchQueue.global(qos:.userInitiated).async {
            let result=try? request(args)
            DispatchQueue.main.async {
                self.busy=false
                guard let result else { self.warning="ZIP 전체를 새 폴더에 다시 풀어 주세요."; return }
                if let issue=result.error { self.warning=issue;return }
                if let path=result.archive {
                    NSWorkspace.shared.open(URL(fileURLWithPath:path))
                    self.note = result.message ?? ""
                } else { self.load() }
            }
        }
    }

    func confirm(_ mod: Mod) {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = mod.name + (mod.restoring ? " 원본을 복구할까요?" : " 이식본을 적용할까요?")
        let scope = mod.restoring
            ? "백업한 원본으로 되돌립니다. 게임에서 바뀐 진행도와 설정은 유지합니다."
            : "기존 모드 파일을 백업하고 이식본으로 교체합니다. 실행 중 충돌이 발생할 수 있습니다."
        alert.informativeText = [mod.id, mod.detail, scope, "작업이 끝날 때까지 게임을 열지 마세요."].joined(separator: "\n\n")
        alert.addButton(withTitle: "취소")
        alert.addButton(withTitle: mod.restoring ? "원본 복구" : "적용")
        if alert.runModal() == .alertSecondButtonReturn { load(mod) }
    }
}

struct UtilityButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.body.weight(.medium)).foregroundColor(.primary)
            .padding(.horizontal, 12).padding(.vertical, 7)
            .background(Color.primary.opacity(configuration.isPressed ? 0.2 : 0.09))
            .cornerRadius(8)
    }
}

@MainActor final class Discovery: ObservableObject {
    @Published var rows: [Mod] = []
    @Published var platform: String
    @Published var gd = "2.2081"
    @Published var online = false
    @Published var query = ""
    @Published var page = 0
    @Published var more = false
    @Published var busy = ""
    @Published var error = ""
    @Published var note = ""

    init(platform: String) { self.platform = platform }

    var ports: [Mod] {
        rows.filter { $0.action == "port" && (online || query.isEmpty ||
            $0.id.localizedCaseInsensitiveContains(query) || $0.name.localizedCaseInsensitiveContains(query)) }
    }
    var candidates: [Mod] { rows.filter { $0.action == "candidate" } }

    func reset() {
        page = 0
        more = false
        rows = []
        error = ""
        note = ""
        if !online { load() }
    }

    func load(_ number: Int = 1) {
        guard busy.isEmpty else { return }
        let args = online ? ["search", platform, gd, String(number), query] : ["discover", platform]
        run(args, online ? "Geode에서 구버전을 찾고 있습니다." : "이식본 기록을 확인하고 있습니다.")
    }

    func download(_ mod: Mod, port: Bool) {
        guard let version = mod.version, let hash = mod.original else { return }
        let unverified = mod.action == "candidate"
        let kind = port ? "port" : (unverified ? "candidate" : "original")
        if unverified {
            let alert = NSAlert()
            alert.alertStyle = .warning
            alert.messageText = "미검증 원본을 받을까요?"
            alert.informativeText = "\(mod.name) \(version) · \(mod.id)\n\nGD \(gd)용 파일입니다. 현재 버전에서 동작하는지 확인되지 않았습니다. Agate의 Unverified 폴더에만 저장합니다."
            alert.addButton(withTitle: "취소")
            alert.addButton(withTitle: "원본 받기")
            guard alert.runModal() == .alertSecondButtonReturn else { return }
        }
        run(["download", platform, kind, mod.id, version, port ? mod.token : hash] + (unverified ? [gd] : []),
            port ? "이식본을 검사하고 있습니다." : "Geode 원본을 받아 검증하고 있습니다.")
    }

    private func run(_ args: [String], _ message: String) {
        guard busy.isEmpty else { return }
        busy = message
        error = ""
        note = ""
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let reply = try request(args)
                DispatchQueue.main.async {
                    self.busy = ""
                    if let issue = reply.error { self.error = issue; return }
                    if let path = reply.archive {
                        self.note = reply.message ?? "저장 완료"
                        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
                    } else {
                        self.rows = reply.items
                        self.page = reply.page ?? 1
                        self.more = reply.more ?? false
                    }
                }
            } catch {
                DispatchQueue.main.async {
                    self.busy = ""
                    self.error = "구버전 모드 요청 실패 · " + error.localizedDescription
                }
            }
        }
    }
}

struct DiscoveryPanel: View {
    @Environment(\.dismiss) var dismiss
    @StateObject private var model: Discovery
    init(platform: String) {
        _model = StateObject(wrappedValue: Discovery(platform: platform))
    }
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Label("구버전 모드 찾기", systemImage: "magnifyingglass").font(.title2.bold())
                Spacer()
                Picker("대상", selection: $model.platform) {
                    Text("Apple Silicon Mac").tag("mac-arm")
                    Text("Intel Mac").tag("mac-intel")
                    Text("Windows x64").tag("win")
                }.fixedSize().onChange(of: model.platform) { model.reset() }
            }
            Picker("목록", selection: $model.online) {
                Text("Agate 이식본").tag(false)
                Text("Geode 구버전 검색").tag(true)
            }.labelsHidden().pickerStyle(.segmented).onChange(of: model.online) {
                model.query = ""
                model.reset()
            }
            HStack {
                if model.online {
                    Picker("원본 GD", selection: $model.gd) {
                        ForEach(["2.2081", "2.2074", "2.206", "2.204"], id: \.self) { Text($0) }
                    }.fixedSize().onChange(of: model.gd) { model.reset() }
                }
                TextField("모드 이름 또는 ID", text: $model.query)
                    .textFieldStyle(.roundedBorder).onSubmit { if model.online { model.load() } }
                    .onChange(of: model.query) { if model.online { model.reset() } }
                if model.online {
                    Button("검색") { model.load() }.buttonStyle(.borderedProminent)
                }
            }
            Text(model.online ? "검색할 때만 검색어와 원본 GD, 플랫폼을 Geode로 보냅니다. 빈 검색어로도 조회할 수 있습니다."
                 : "GD 2.2091 · Geode 6.1.0용 공개 이식본입니다. 원본 받기는 Geode에서 이전 파일을 내려받습니다.")
                .foregroundColor(.secondary).font(.callout)
            if !model.busy.isEmpty {
                HStack { ProgressView().controlSize(.small); Text(model.busy) }
            }
            if !model.error.isEmpty { Text(model.error).foregroundColor(.red).textSelection(.enabled) }
            if !model.note.isEmpty { Text(model.note).foregroundColor(.green) }
            ScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    if model.page > 0 && model.ports.isEmpty && model.candidates.isEmpty {
                        Text("일치하는 모드가 없습니다.").padding()
                    }
                    section("Agate 이식본", model.ports, true)
                    section("미검증 후보 · 구버전 원본만 제공", model.candidates, false)
                }.frame(maxWidth: .infinity, alignment: .leading)
            }.id(model.page)
            Divider()
            HStack {
                Text("게임 폴더 밖에 저장합니다. 자동 설치되지 않습니다.").font(.callout).foregroundColor(.secondary)
                Spacer()
                if model.online && model.page > 0 {
                    Button("이전") { model.load(model.page-1) }.disabled(model.page <= 1)
                    Text("\(model.page)쪽")
                    Button("다음") { model.load(model.page+1) }.disabled(!model.more)
                }
                Button("닫기") { dismiss() }.keyboardShortcut(.cancelAction)
            }
        }.padding(20).frame(width: 710, height: 555)
            .disabled(!model.busy.isEmpty).interactiveDismissDisabled(!model.busy.isEmpty)
            .onAppear { model.load() }
    }

    @ViewBuilder func section(_ title: String, _ mods: [Mod], _ port: Bool) -> some View {
        if !mods.isEmpty {
            Text("\(title)  \(mods.count)").font(.headline).foregroundColor(port ? .teal : .orange)
            ForEach(mods) { mod in
                HStack {
                    VStack(alignment: .leading, spacing: 4) {
                        Text(mod.name + "  v" + (mod.version ?? "")).font(.headline)
                        Text(mod.id).font(.caption).textSelection(.enabled)
                        Text(mod.detail).foregroundColor(mod.detail.contains("실패") ? .orange : .secondary)
                            .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                    }
                    Spacer()
                    Button("원본 받기") { model.download(mod, port: false) }
                    if port {
                        Button("이식본 받기") { model.download(mod, port: true) }.buttonStyle(.borderedProminent)
                    }
                }.padding(12).background(Color.primary.opacity(0.055)).cornerRadius(10)
            }
        }
    }
}

@MainActor
func privacy(startup: Bool) {
    DispatchQueue.global(qos: .utility).async {
        let state = (try? request(["first-run","state"]).message) ?? "unavailable"
        DispatchQueue.main.async {
            defer { if startup { incidentTask(["scan"]) } }
            let alert = NSAlert()
            alert.messageText = "최초 실행 통계"
            if state == "ask" || (!startup && state == "off") {
                alert.messageText = "Agate의 최초 실행 통계에 참여할까요?"
                alert.informativeText = "운영체제 종류, 앱 버전, 무작위 중복 방지 값만 Agate 서버에 한 번 보내요. 계정, 기기 번호, 모드 목록, 오류 기록은 보내지 않아요.\n\n실패하면 7일 동안 앱을 열 때 재시도해요. 통계 설정에서 중단할 수 있어요. 이미 합산된 기록은 개별 삭제할 수 없어요. 거절해도 모든 기능을 쓸 수 있어요."
                alert.addButton(withTitle:"참여 안 함").keyEquivalent = "\u{1b}"
                alert.addButton(withTitle:"한 번 보내기")
                let choice = alert.runModal() == .alertSecondButtonReturn ? "accept" : "decline"
                DispatchQueue.global(qos: .utility).async {
                    let saved = try? request(["first-run", choice])
                    if choice == "accept" && saved?.message == "pending" {
                        _ = try? request(["first-run","send"])
                    }
                }
            } else if state == "pending" {
                if startup {
                    DispatchQueue.global(qos: .utility).async { _ = try? request(["first-run","send"]) }
                } else {
                    alert.informativeText = "전송 대기 중이에요. 이후 재시도를 중단할까요?"
                    alert.addButton(withTitle:"유지")
                    alert.addButton(withTitle:"재시도 중단")
                    if alert.runModal() == .alertSecondButtonReturn {
                        _ = try? request(["first-run","decline"])
                    }
                }
            } else if !startup {
                alert.informativeText = state == "sent" ? "전송을 마쳤어요. 더 이상 전송하지 않아요." :
                    state == "expired" ? "재시도가 종료됐어요. 더 이상 전송하지 않아요." : "통계 설정을 읽을 수 없어요."
                alert.runModal()
            }
        }
    }
}

@MainActor
func incidentTask(_ args: [String]) {
    DispatchQueue.global(qos: .utility).async {
        let result = try? request(["incidents"] + args)
        DispatchQueue.main.async {
            let alert = NSAlert()
            alert.messageText = "모드 오류 제보"
            guard let result, result.error == nil else {
                if args.first != "scan" {
                    alert.informativeText = "설정을 확인할 수 없어요. 잠시 후 다시 시도하세요."
                    alert.runModal()
                }
                return
            }
            if ["scan","accept","skip"].contains(args[0]) {
                guard let row = result.items.first else { return }
                alert.informativeText = row.detail + "\n\n이 요약과 임의의 사건 번호만 보낼까요? 스택만으로 원인을 확정할 수 없어요."
                alert.addButton(withTitle:"보류").keyEquivalent = "\u{1b}"
                alert.addButton(withTitle:"보내기")
                alert.addButton(withTitle:"삭제")
                let choice = alert.runModal()
                if choice == .alertSecondButtonReturn { incidentTask(["accept",row.id]) }
                if choice == .alertThirdButtonReturn { incidentTask(["skip",row.id]) }
            } else if args[0] == "state" {
                let mode = result.message ?? "off"
                let title = mode == "auto" ? "요약만 자동 전송" : (mode == "review" ? "보내기 전에 확인" : "꺼짐")
                alert.informativeText = title + " · 대기 \(result.page ?? 0)건\n" + (result.archive ?? "") +
                    "\n\n선택한 Geode crashlogs 또는 logs 폴더에서 동의 후 새로 생긴 .log만 앱 실행 때 확인해요. 모드 ID와 버전, OS, GD·Geode 버전, 오류 종류와 근거, 임의의 사건 번호만 보내요. 원본 로그와 경로는 보내지 않아요.\n\n로더가 한 모드의 실패를 명시한 경우만 자동으로 보내요. 크래시는 먼저 확인해요. 설정 변경 시 대기 중인 요약을 지워요."
                alert.addButton(withTitle:"닫기")
                alert.addButton(withTitle:"보내기 전에 확인 · 폴더 선택")
                alert.addButton(withTitle:"요약만 자동 전송 · 폴더 선택")
                if mode != "off" {
                    alert.addButton(withTitle:"지금 확인 및 재시도")
                    alert.addButton(withTitle:"끄고 대기열 삭제")
                }
                let choice = alert.runModal().rawValue
                switch choice {
                case 1001,1002:
                    break
                case 1003: incidentTask(["scan"]); return
                case 1004: incidentTask(["off"]); return
                default: return
                }
                let panel = NSOpenPanel()
                panel.canChooseFiles = false
                panel.canChooseDirectories = true
                panel.prompt = "이 폴더 사용"
                if panel.runModal() == .OK, let url = panel.url {
                    incidentTask([choice == 1001 ? "review" : "auto",url.path])
                }
            } else {
                alert.informativeText = "설정을 저장했어요. 기존 대기열은 비웠어요."
                alert.runModal()
            }
        }
    }
}

struct Panel: View {
    @State private var discovering = false
    @StateObject var model = Manager()
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                Image(systemName: "hexagon.fill").font(.system(size: 33)).foregroundColor(.teal)
                    .overlay(Image(systemName: "arrow.triangle.2.circlepath").foregroundColor(.white))
                VStack(alignment: .leading, spacing: 4) {
                    Text("Agate  /  모드 관리").font(.title2.bold())
                    Text("이식 대상  GD 2.2091   ·   Geode 6.1.0   ·   " + model.cpu).foregroundColor(.secondary)
                }
                Spacer()
                Button { discovering = true } label: { Label("구버전 모드 찾기", systemImage: "magnifyingglass") }
                    .buttonStyle(UtilityButton()).disabled(model.busy)
                    .sheet(isPresented: $discovering) {
                        DiscoveryPanel(platform: model.cpu == "Intel Mac" ? "mac-intel" : "mac-arm")
                    }
                Button { model.load() } label: { Label("새로고침", systemImage: "arrow.clockwise") }
                    .buttonStyle(UtilityButton()).keyboardShortcut("r").disabled(model.busy)
            }
            HStack {
                TextField("모드 이름 또는 ID 검색", text: $model.query).textFieldStyle(.roundedBorder)
                Text(String(model.filtered.count) + "개").foregroundColor(.secondary)
                Spacer(minLength: 18)
                Button("모드 폴더 선택") {
                    let dialog=NSOpenPanel()
                    dialog.canChooseDirectories=true;dialog.canChooseFiles=false
                    dialog.prompt="mods 폴더 선택"
                    if dialog.runModal() == .OK, let url=dialog.url {
                        model.runTool(["folder",url.path])
                    }
                }.disabled(model.busy)
                Button("호환성 분석") { model.runTool(["scan"]) }
                    .buttonStyle(.borderedProminent).disabled(model.busy)
            }
            if model.busy {
                HStack { ProgressView().controlSize(.small); Text("파일 확인 중입니다. 게임을 실행하지 마세요.") }
            }
            if !model.blocked.isEmpty { Text(model.blocked).foregroundColor(.orange) }
            if !model.warning.isEmpty { Text(model.warning).foregroundColor(.red).textSelection(.enabled) }
            if !model.note.isEmpty { Label(model.note, systemImage: "checkmark.circle.fill").foregroundColor(.green) }
            ScrollView {
                VStack(spacing: 10) {
                    if model.rows.isEmpty && !model.busy {
                        Text("구버전 모드 찾기에서 원본과 공개 이식본을 검색할 수 있습니다.").padding()
                    }
                    if !model.rows.isEmpty && model.filtered.isEmpty {
                        Text("검색 결과가 없습니다.").padding()
                    }
                    ForEach(model.filtered) { mod in
                        HStack(spacing: 14) {
                            Image(systemName: mod.restoring ? "checkmark.circle.fill" : "shippingbox")
                                .font(.title2).foregroundColor(mod.restoring ? .teal : .secondary)
                            VStack(alignment: .leading, spacing: 6) {
                                HStack { Text(mod.name).font(.headline); Text(mod.version ?? "").foregroundColor(.secondary) }
                                Text(mod.detail).foregroundColor(mod.action.isEmpty ? .orange : .secondary)
                                    .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                            }
                            Spacer()
                            Button(mod.restoring ? "원본 복구" : (mod.action.isEmpty ? "보류" : "적용")) {
                                model.confirm(mod)
                            }.buttonStyle(.borderedProminent).tint(mod.restoring ? .teal : .blue)
                                .disabled(model.busy || !model.blocked.isEmpty || mod.action.isEmpty)
                        }.padding(16).background(Color.primary.opacity(0.055)).cornerRadius(12)
                    }
                }.padding(.horizontal, 1)
            }
            Divider()
            HStack {
                Text("게임을 종료해도 이식본은 유지됩니다. 되돌리려면 원본 복구를 누르세요.")
                    .foregroundColor(.secondary)
                Spacer()
                Button("모드 오류 제보") { incidentTask(["state"]) }.buttonStyle(UtilityButton())
                Button("통계 설정") { privacy(startup: false) }.buttonStyle(UtilityButton())
                Button("백업 폴더") {
                    NSWorkspace.shared.open(FileManager.default.homeDirectoryForCurrentUser
                        .appendingPathComponent("Library/Application Support/Agate/Desktop/Backups"))
                }.buttonStyle(UtilityButton())
            }
        }.padding(22).frame(minWidth: 660, minHeight: 440).background(Color(nsColor: .windowBackgroundColor)).onAppear { model.load() }
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

if CommandLine.arguments.dropFirst().first == "--check" {
    let result = try request(["discover","mac-arm"])
    print("Agate",result.items.count)
    exit(result.items.isEmpty ? 1 : 0)
}
let app = NSApplication.shared
let delegate = Delegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 840, height: 600),
                      styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
window.title = "Agate @VERSION@"
window.contentView = NSHostingView(rootView: Panel())
window.isReleasedWhenClosed = false
window.minSize = NSSize(width:780,height:470)
window.center()
window.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps: true)
DispatchQueue.main.async { privacy(startup: true) }
app.run()
