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
    @AppStorage(Einstellungen.darstellungSchluessel) private var darstellung = "system"
    @AppStorage(Einstellungen.haeufigSchluessel) private var haeufigZeigen = true
    @AppStorage(Einstellungen.nachAbspielenSchluessel) private var nachAbspielen = "jetzt"
    @State private var hoerdaten: Hoerdaten?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 30) {
                Text("Einstellungen")
                    .font(.system(size: 46, weight: .bold, design: .serif))
                    .foregroundStyle(Farben.text)

                VStack(alignment: .leading, spacing: 12) {
                    Text("SERVERADRESSE")
                        .font(.system(size: 22, weight: .medium))
                        .foregroundStyle(Farben.still)
                    TextField("http://server:5060", text: $adresse)
                        .textFieldStyle(.plain)
                        .font(.system(size: 30))
                        .padding(18)
                        .background(Farben.blatt)
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                    Button("Übernehmen") {
                        if let url = URL(string: adresse.trimmingCharacters(in: .whitespaces)),
                           url.scheme != nil {
                            zustand.basis = url
                            Task { await versionLaden() }
                        } else {
                            zustand.zeige("Die Adresse ist ungültig.")
                        }
                    }
                    .font(.system(size: 26))
                }

                VStack(alignment: .leading, spacing: 14) {
                    Text("DARSTELLUNG")
                        .font(.system(size: 22, weight: .medium))
                        .foregroundStyle(Farben.still)
                    HStack(spacing: 16) {
                        ForEach([("system", "System"), ("hell", "Hell"), ("dunkel", "Dunkel")], id: \.0) { wert, name in
                            Button(name) { darstellung = wert }
                                .buttonStyle(PillenStil(haupt: darstellung == wert))
                        }
                    }
                    Text("System folgt der Einstellung des Apple TV, auch „Automatisch“ nach Tageszeit.")
                        .font(.system(size: 22))
                        .foregroundStyle(Farben.leise)
                }

                VStack(alignment: .leading, spacing: 14) {
                    Text("NACH „ABSPIELEN“")
                        .font(.system(size: 22, weight: .medium))
                        .foregroundStyle(Farben.still)
                    HStack(spacing: 16) {
                        ForEach([("jetzt", "Zu „Es läuft“"), ("bleiben", "Hier bleiben")], id: \.0) { wert, name in
                            Button(name) { nachAbspielen = wert }
                                .buttonStyle(PillenStil(haupt: nachAbspielen == wert))
                        }
                    }
                    Text("Startet ein Album oder Titel, zeigt die App „Es läuft“. Anhängen bleibt auf der Seite.")
                        .font(.system(size: 22))
                        .foregroundStyle(Farben.leise)
                }

                hoerdatenAbschnitt

                VStack(alignment: .leading, spacing: 10) {
                    Text("VERBINDUNG")
                        .font(.system(size: 22, weight: .medium))
                        .foregroundStyle(Farben.still)
                    Text(zustand.verbunden ? "verbunden" : "getrennt – neuer Versuch läuft")
                        .font(.system(size: 28))
                        .foregroundStyle(zustand.verbunden ? Farben.gruen : Farben.orange)
                    if let v = version {
                        Text("API-Version \(v.api ?? 0) · Steuerung \(v.steuerung == true ? "an" : "aus") · Navidrome \(v.navidrome == true ? "an" : "aus")")
                            .font(.system(size: 24))
                            .foregroundStyle(Farben.leise)
                        if (v.api ?? 0) != 1 {
                            Hinweisleiste(text: "Diese App erwartet API-Version 1. Der Server meldet \(v.api ?? 0) – Anzeige möglicherweise unvollständig.")
                        }
                    }
                }
            }
            .padding(.horizontal, 80).padding(.vertical, 50)
        }
        .background(Farben.grund)
        .task { await versionLaden() }
    }

    private func versionLaden() async {
        version = try? await zustand.client.hole("api/version", Versionsantwort.self)
        hoerdaten = try? await zustand.client.hole("api/hoerdaten", Hoerdaten.self)
    }

    /// Nur Anzeige: Konten und Token stehen in liner.env auf dem Server.
    private var hoerdatenAbschnitt: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("HÖRDATEN")
                .font(.system(size: 22, weight: .medium))
                .foregroundStyle(Farben.still)
            if let h = hoerdaten {
                Text(hoerverlaufZeile(h))
                    .font(.system(size: 28)).foregroundStyle(Farben.text)
                Text(scrobbelZeile(h))
                    .font(.system(size: 24)).foregroundStyle(Farben.leise)
            } else {
                Text("Vom Server nicht gemeldet.")
                    .font(.system(size: 24)).foregroundStyle(Farben.leise)
            }
            HStack(spacing: 16) {
                Button(haeufigZeigen ? "„Am häufigsten gehört“: an" : "„Am häufigsten gehört“: aus") {
                    haeufigZeigen.toggle()
                }
                .buttonStyle(PillenStil(haupt: haeufigZeigen))
            }
            Text("Konten und Zugänge werden in liner.env auf dem Server eingetragen.")
                .font(.system(size: 22)).foregroundStyle(Farben.leise)
        }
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

    private func hoerverlaufZeile(_ h: Hoerdaten) -> String {
        var teile = ["Hörverlauf: \(Self.dienst(h.quelle))"]
        let gezaehlt = (h.konten ?? []).filter { $0.gezaehlt == true }
        if let a = Self.datum(gezaehlt.compactMap(\.abgeglichen).max() ?? h.zugeordnetAm) {
            teile.append("zuletzt abgeglichen \(a)")
        }
        if let q = h.quote {
            teile.append("\(q.formatted(.number.precision(.fractionLength(1)).locale(Locale(identifier: "de_DE")))) % zugeordnet")
        }
        return teile.joined(separator: " · ")
    }

    private func scrobbelZeile(_ h: Hoerdaten) -> String {
        let ziele = h.scrobbelnAn ?? []
        if ziele.isEmpty { return "Scrobbeln: aus" }
        return "Scrobbeln an: " + ziele.map { z in
            var t = Self.dienst(z.ziel)
            if z.bereit != true { t += " (ohne Zugang, sammelt)" }
            else if (z.offen ?? 0) > 0 { t += " (\(z.offen!) offen)" }
            return t
        }.joined(separator: ", ")
    }
}
