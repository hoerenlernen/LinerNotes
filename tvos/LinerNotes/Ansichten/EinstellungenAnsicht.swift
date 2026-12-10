// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  EinstellungenAnsicht.swift
//  Serveradresse und Zustand der Verbindung.
//

import SwiftUI

struct EinstellungenAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var adresse = Einstellungen.serverAdresse
    @State private var version: Versionsantwort?
    @State private var hoerdaten: Hoerdaten?
    @State private var zahlen: BibliothekZahlen?
    @AppStorage(Einstellungen.darstellungSchluessel) private var darstellung = "system"
    @AppStorage(Einstellungen.haeufigSchluessel) private var haeufigZeigen = true
    @AppStorage(Einstellungen.nameSchluessel) private var name = ""
    @AppStorage(Einstellungen.nachAbspielenSchluessel) private var nachAbspielen = "jetzt"
    @AppStorage(Einstellungen.ruheModusSchluessel) private var ruheModus = "notes"
    @AppStorage(Einstellungen.ruheNachSchluessel) private var ruheNach = 3
    @AppStorage(Einstellungen.pauseDunkelSchluessel) private var pauseDunkel = 15

    /// Entwurf „Einstellungen": nur Darstellung, „Nach Abspielen", der
    /// Ruhemodus und der Schalter „Am häufigsten gehört" sind änderbar; alles andere zeigt den
    /// Stand des Servers. Konten und Schlüssel werden auf dem Server
    /// eingerichtet. Ausnahme: ohne Verbindung lässt sich die Adresse
    /// eintragen, sonst käme man von einer falschen Adresse nicht mehr weg.
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 40) {
                Text("Settings").font(Schrift.titel(72, .bold)).foregroundStyle(Farben.titel)

                gruppe(String(localized: "Appearance")) {
                    nameFeld
                    zeile(String(localized: "Theme"), String(localized: "System follows the Apple TV setting, including “Automatic” by time of day"),
                          ["system": String(localized: "System"), "hell": String(localized: "Light"), "dunkel": String(localized: "Dark")][darstellung, default: String(localized: "System")] + " ›") {
                        darstellung = ["system": "hell", "hell": "dunkel", "dunkel": "system"][darstellung, default: "system"]
                    }
                    zeile(String(localized: "After “Play”"), nachAbspielen == "bleiben" ? String(localized: "Stays on the page you are on")
                                                                        : String(localized: "Switches to “Now Playing”; adding to the queue stays on the page"),
                          (nachAbspielen == "bleiben" ? String(localized: "Stay Here") : String(localized: "Go to “Now Playing”")) + " ›") {
                        nachAbspielen = nachAbspielen == "bleiben" ? "jetzt" : "bleiben"
                    }
                }

                gruppe(String(localized: "Ambient Mode")) {
                    zeile(String(localized: "Ambient Mode"), String(localized: "Shows the cover full screen while music plays, optionally with liner notes"),
                          ["aus": String(localized: "Off"), "cover": String(localized: "Cover"), "notes": String(localized: "Cover with Liner Notes")][ruheModus,
                                                                                          default: String(localized: "Cover with Liner Notes")] + " ›") {
                        ruheModus = ["notes": "aus", "aus": "cover", "cover": "notes"][ruheModus, default: "notes"]
                    }
                    if ruheModus != "aus" {
                        zeile(String(localized: "Start After"), String(localized: "Without input from the remote"), ruheNach == 1 ? String(localized: "1 minute ›") : String(localized: "\(ruheNach) minutes ›")) {
                            ruheNach = Self.naechster(ruheNach, in: [1, 3, 5, 10])
                        }
                    }
                    zeile(String(localized: "Dim When Paused After"), String(localized: "Protects the TV from burn-in"), String(localized: "\(pauseDunkel) minutes ›")) {
                        pauseDunkel = Self.naechster(pauseDunkel, in: [5, 15, 30])
                    }
                }

                gruppe(String(localized: "Server")) {
                    zeile(String(localized: "Address"), String(localized: "LinerNotes server on your home network"), host)
                    if !zustand.verbunden { adressFeld }
                    zeile(String(localized: "Connection"), verbindungsText, zustand.verbunden ? String(localized: "connected") : String(localized: "disconnected"),
                          wertFarbe: zustand.verbunden ? Farben.gruen : Farben.orange)
                }

                gruppe(String(localized: "Listening Data")) {
                    zeile(String(localized: "Play Counts From"), hoerzahlenHilfe, hoerdaten.map { Self.dienst($0.quelle) } ?? "–")
                    zeile(String(localized: "Scrobbling To"), String(localized: "Linn playback from LinerNotes"), scrobbelZiele)
                    zeile(String(localized: "Show “Most Played”"), String(localized: "Hides the sort option and “Your Week” when off"),
                          (haeufigZeigen ? String(localized: "On") : String(localized: "Off")) + " ›") { haeufigZeigen.toggle() }
                }

                gruppe(String(localized: "Note")) {
                    zeile(String(localized: "Accounts and Keys"),
                          String(localized: "Set up on the server (liner.env or web interface), not on the TV"), "")
                }

                gruppe(String(localized: "About")) {
                    zeile(String(localized: "Library"), bibliothekText, "")
                    zeile(String(localized: "Version"), String(localized: "App \(appVersion) · server API \(version?.api.map(String.init) ?? "–")"), "")
                    zeile(String(localized: "Developed by"), "Goran Ristic", "")
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task { await laden() }
    }

    private func laden() async {
        version = try? await zustand.client.hole("api/version", Versionsantwort.self)
        hoerdaten = try? await zustand.client.hole("api/hoerdaten", Hoerdaten.self)
        zahlen = await zustand.zahlenLaden()
    }

    // MARK: Bausteine

    private func gruppe<Inhalt: View>(_ titel: String, @ViewBuilder _ inhalt: () -> Inhalt) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(titel).font(Schrift.titel(36)).foregroundStyle(Farben.titel)
            VStack(alignment: .leading, spacing: 4) { inhalt() }
        }
        .focusSection()
    }

    /// Eine Zeile: Name, Hilfe, Wert rechts. Mit `aktion` änderbar, sonst nur
    /// fokussierbar (damit die Seite mit der Fernbedienung scrollt).
    private func zeile(_ name: String, _ hilfe: String, _ wert: String, wertFarbe: Color? = nil,
                       aktion: (() -> Void)? = nil) -> some View {
        Button { aktion?() } label: {
            HStack(alignment: .center, spacing: 30) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(name).font(Schrift.text(28, .semibold)).foregroundStyle(Farben.titel)
                    if !hilfe.isEmpty {
                        Text(hilfe).font(Schrift.text(21)).foregroundStyle(Farben.leise)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                Spacer(minLength: 20)
                if !wert.isEmpty {
                    Text(wert).font(Schrift.text(26, .semibold))
                        .foregroundStyle(wertFarbe ?? (aktion == nil ? Farben.leise : Farben.akzent))
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .buttonStyle(ZeilenStil())
    }

    /// Name für die Begrüßung (Tastatur der Fernbedienung oder Diktat).
    private var nameFeld: some View {
        HStack(alignment: .center, spacing: 30) {
            VStack(alignment: .leading, spacing: 4) {
                Text("Your Name").font(Schrift.text(28, .semibold)).foregroundStyle(Farben.titel)
                Text("For the greeting on Discover; leave empty for none")
                    .font(Schrift.text(21)).foregroundStyle(Farben.leise)
            }
            Spacer(minLength: 20)
            TextField(String(localized: "Name"), text: $name)
                .font(Schrift.text(26))
                .frame(width: 420)
        }
        .padding(.horizontal, 24)
    }

    private var adressFeld: some View {
        HStack(spacing: 16) {
            TextField("http://server:5060", text: $adresse)
                .font(Schrift.text(28))
            Button("Apply") {
                if let url = URL(string: adresse.trimmingCharacters(in: .whitespaces)), url.scheme != nil {
                    zustand.basis = url
                    Task { await laden() }
                } else {
                    zustand.zeige(String(localized: "The address is invalid."))
                }
            }
            .buttonStyle(PillenStil(klein: true))
        }
        .padding(.horizontal, 24)
    }

    // MARK: Texte

    private var host: String {
        let u = URL(string: Einstellungen.serverAdresse)
        return u?.host ?? Einstellungen.serverAdresse
    }

    private var verbindungsText: String {
        guard let v = version else { return zustand.verbunden ? String(localized: "API version unknown") : String(localized: "retrying") }
        let an = String(localized: "on"), aus = String(localized: "off")
        var t = String(localized: "API version \(v.api ?? 0) · control \(v.steuerung == true ? an : aus) · Navidrome \(v.navidrome == true ? an : aus)")
        if (v.api ?? 0) != 1 { t += String(localized: " · app expects API 1") }
        return t
    }

    private var hoerzahlenHilfe: String {
        guard let h = hoerdaten else { return String(localized: "Basis for “Most Played” and “Your Week”") }
        var teile = [String(localized: "Basis for “Most Played” and “Your Week”")]
        let gezaehlt = (h.konten ?? []).filter { $0.gezaehlt == true }
        if let a = Self.datum(gezaehlt.compactMap(\.abgeglichen).max() ?? h.zugeordnetAm) {
            teile.append(String(localized: "last synced \(a)"))
        }
        if let q = h.quote {
            teile.append(String(localized: "\(q.formatted(.number.precision(.fractionLength(1)))) % matched"))
        }
        return teile.joined(separator: " · ")
    }

    private var scrobbelZiele: String {
        guard let h = hoerdaten else { return "–" }
        let ziele = h.scrobbelnAn ?? []
        if ziele.isEmpty { return "aus" }
        return ziele.map { z in
            var t = Self.dienst(z.ziel)
            if z.bereit != true { t += String(localized: " (collecting)") }
            return t
        }.joined(separator: ", ")
    }

    private var bibliothekText: String {
        guard let z = zahlen, let alben = z.alben else { return String(localized: "not reported by the server") }
        let f: (Int?) -> String = { ($0 ?? 0).formatted(.number) }
        return String(localized: "\(f(z.kuenstler)) artists · \(f(alben)) albums in \(f(z.werke)) works · \(f(z.titel)) tracks")
            + ((z.mitwirkende ?? 0) > 0 ? String(localized: " · \(f(z.mitwirkende)) contributors") : "")
    }

    private var appVersion: String {
        let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?"
        let b = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "?"
        return "\(v) (\(b))"
    }

    /// Nächster Wert der Auswahl, nach dem letzten wieder der erste.
    private static func naechster(_ wert: Int, in werte: [Int]) -> Int {
        guard let i = werte.firstIndex(of: wert) else { return werte[min(1, werte.count - 1)] }
        return werte[(i + 1) % werte.count]
    }

    private static func dienst(_ s: String) -> String {
        switch s {
        case "lastfm": return "Last.fm"
        case "listenbrainz": return "ListenBrainz"
        case "lokal": return String(localized: "this server only")
        default: return s
        }
    }

    private static func datum(_ t: Double?) -> String? {
        guard let t else { return nil }
        let f = DateFormatter()
        f.setLocalizedDateFormatFromTemplate("dMMMHHmm")
        return f.string(from: Date(timeIntervalSince1970: t))
    }

}
