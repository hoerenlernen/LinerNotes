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
                Text("Einstellungen").font(Schrift.titel(72, .bold)).foregroundStyle(Farben.titel)

                gruppe("Darstellung") {
                    zeile("Erscheinungsbild", "System folgt der Apple-TV-Einstellung, auch „Automatisch“ nach Tageszeit",
                          ["system": "System", "hell": "Hell", "dunkel": "Dunkel"][darstellung, default: "System"] + " ›") {
                        darstellung = ["system": "hell", "hell": "dunkel", "dunkel": "system"][darstellung, default: "system"]
                    }
                    zeile("Nach „Abspielen“", nachAbspielen == "bleiben" ? "Bleibt auf der Seite, auf der du gerade bist"
                                                                        : "Wechselt zu „Es läuft“; Anhängen bleibt auf der Seite",
                          (nachAbspielen == "bleiben" ? "Hier bleiben" : "Zu „Es läuft“") + " ›") {
                        nachAbspielen = nachAbspielen == "bleiben" ? "jetzt" : "bleiben"
                    }
                }

                gruppe("Ruhemodus") {
                    zeile("Ruhemodus", "Zeigt bei laufender Musik das Cover im Vollbild, optional mit Liner Notes",
                          ["aus": "Aus", "cover": "Cover", "notes": "Cover mit Liner Notes"][ruheModus,
                                                                                          default: "Cover mit Liner Notes"] + " ›") {
                        ruheModus = ["notes": "aus", "aus": "cover", "cover": "notes"][ruheModus, default: "notes"]
                    }
                    if ruheModus != "aus" {
                        zeile("Starten nach", "Ohne Eingabe der Fernbedienung", "\(ruheNach) \(ruheNach == 1 ? "Minute" : "Minuten") ›") {
                            ruheNach = Self.naechster(ruheNach, in: [1, 3, 5, 10])
                        }
                    }
                    zeile("Bei Pause abdunkeln nach", "Schützt den Fernseher vor Einbrennen", "\(pauseDunkel) Minuten ›") {
                        pauseDunkel = Self.naechster(pauseDunkel, in: [5, 15, 30])
                    }
                }

                gruppe("Server") {
                    zeile("Adresse", "LinerNotes-Server im Heimnetz", host)
                    if !zustand.verbunden { adressFeld }
                    zeile("Verbindung", verbindungsText, zustand.verbunden ? "verbunden" : "getrennt",
                          wertFarbe: zustand.verbunden ? Farben.gruen : Farben.orange)
                }

                gruppe("Hördaten") {
                    zeile("Hörzahlen aus", hoerzahlenHilfe, hoerdaten.map { Self.dienst($0.quelle) } ?? "–")
                    zeile("Scrobbeln an", "Linn-Wiedergaben aus LinerNotes", scrobbelZiele)
                    zeile("„Am häufigsten gehört“ anzeigen", "Blendet Sortierung und „Deine Woche“ aus, wenn aus",
                          (haeufigZeigen ? "An" : "Aus") + " ›") { haeufigZeigen.toggle() }
                }

                gruppe("Hinweis") {
                    zeile("Konten und Schlüssel",
                          "Werden auf dem Server eingerichtet (liner.env oder Weboberfläche), nicht am Fernseher", "")
                }

                gruppe("Über") {
                    zeile("Bibliothek", bibliothekText, "")
                    zeile("Version", "App \(appVersion) · Server-API \(version?.api.map(String.init) ?? "–")", "")
                    zeile("Entwickelt von", "Goran Ristic", "")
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

    private var adressFeld: some View {
        HStack(spacing: 16) {
            TextField("http://server:5060", text: $adresse)
                .font(Schrift.text(28))
            Button("Übernehmen") {
                if let url = URL(string: adresse.trimmingCharacters(in: .whitespaces)), url.scheme != nil {
                    zustand.basis = url
                    Task { await laden() }
                } else {
                    zustand.zeige("Die Adresse ist ungültig.")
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
        guard let v = version else { return zustand.verbunden ? "API-Version unbekannt" : "neuer Versuch läuft" }
        var t = "API-Version \(v.api ?? 0) · Steuerung \(v.steuerung == true ? "an" : "aus") · Navidrome \(v.navidrome == true ? "an" : "aus")"
        if (v.api ?? 0) != 1 { t += " · App erwartet API 1" }
        return t
    }

    private var hoerzahlenHilfe: String {
        guard let h = hoerdaten else { return "Grundlage für „Am häufigsten gehört“ und „Deine Woche“" }
        var teile = ["Grundlage für „Am häufigsten gehört“ und „Deine Woche“"]
        let gezaehlt = (h.konten ?? []).filter { $0.gezaehlt == true }
        if let a = Self.datum(gezaehlt.compactMap(\.abgeglichen).max() ?? h.zugeordnetAm) {
            teile.append("zuletzt abgeglichen \(a)")
        }
        if let q = h.quote {
            teile.append("\(q.formatted(.number.precision(.fractionLength(1)).locale(Locale(identifier: "de_DE")))) % zugeordnet")
        }
        return teile.joined(separator: " · ")
    }

    private var scrobbelZiele: String {
        guard let h = hoerdaten else { return "–" }
        let ziele = h.scrobbelnAn ?? []
        if ziele.isEmpty { return "aus" }
        return ziele.map { z in
            var t = Self.dienst(z.ziel)
            if z.bereit != true { t += " (sammelt)" }
            return t
        }.joined(separator: ", ")
    }

    private var bibliothekText: String {
        guard let z = zahlen, let alben = z.alben else { return "vom Server nicht gemeldet" }
        let f: (Int?) -> String = { ($0 ?? 0).formatted(.number.locale(Locale(identifier: "de_DE"))) }
        return "\(f(z.kuenstler)) Künstler · \(f(alben)) Alben in \(f(z.werke)) Werken · \(f(z.titel)) Titel"
            + ((z.mitwirkende ?? 0) > 0 ? " · \(f(z.mitwirkende)) Mitwirkende" : "")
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
        case "lokal": return "nur dieser Server"
        default: return s
        }
    }

    private static func datum(_ t: Double?) -> String? {
        guard let t else { return nil }
        let f = DateFormatter()
        f.locale = Locale(identifier: "de_DE")
        f.dateFormat = "d. MMM, HH:mm"
        return f.string(from: Date(timeIntervalSince1970: t))
    }

}
