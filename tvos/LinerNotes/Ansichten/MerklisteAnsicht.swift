// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  MerklisteAnsicht.swift
//  Gemerkt – nach dem Entwurf „Gemerkt" (Design-LinerNotes).
//
//  Kopf: Alle abspielen, Zufällig, Sortieren. Je Titel: Auswahl spielt ihn
//  sofort; die fokussierte Zeile öffnet sich und zeigt „Als Nächstes",
//  „Anhängen", „Zum Album" und das Herz (nach rechts erreichbar). Langes
//  Drücken öffnet dieselben Wege als Kontextmenü.
//
//  Gespielt wird per ID (Album + Disc/Nummer), aufgelöst beim Server.
//  Titel ohne Bibliotheksdatei (über Roon gemerkt) laufen über die
//  Titelsuche des Servers; „Als Nächstes" gibt es für sie nicht.
//

import SwiftUI

struct MerklisteAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @FocusState private var fokus: String?
    @State private var sortierung: Sortierung = .zuletzt

    enum Sortierung: String, CaseIterable, Identifiable {
        case zuletzt = "zuletzt gemerkt", interpret = "Interpret", titel = "Titel", album = "Album"
        var id: String { rawValue }
    }

    private var eintraege: [Merkeintrag] {
        let liste = zustand.merkliste
        switch sortierung {
        case .zuletzt:   return liste
        case .interpret: return liste.sorted { ($0.artist ?? "").localizedCaseInsensitiveCompare($1.artist ?? "") == .orderedAscending }
        case .titel:     return liste.sorted { ($0.titel ?? "").localizedCaseInsensitiveCompare($1.titel ?? "") == .orderedAscending }
        case .album:     return liste.sorted { ($0.album ?? "").localizedCaseInsensitiveCompare($1.album ?? "") == .orderedAscending }
        }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                kopf
                if zustand.merkliste.isEmpty {
                    Text("Noch nichts gemerkt. Das Herz auf „Es läuft“ legt Titel hierher.")
                        .font(Schrift.text(28))
                        .foregroundStyle(Farben.leise)
                } else {
                    LazyVStack(alignment: .leading, spacing: 6) {
                        ForEach(eintraege) { e in zeile(e) }
                    }
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task { await zustand.merklisteLaden() }
    }

    private var kopf: some View {
        HStack(alignment: .bottom) {
            VStack(alignment: .leading, spacing: 6) {
                Text("Gemerkt")
                    .font(Schrift.titel(72))
                    .foregroundStyle(Farben.titel)
                Text("\(zustand.merkliste.count) Titel · auch in Navidrome markiert")
                    .font(Schrift.text(24))
                    .foregroundStyle(Farben.leise)
            }
            Spacer()
            if zustand.steuerungAn && !zustand.merkliste.isEmpty {
                HStack(spacing: 18) {
                    Button("Alle abspielen") { zustand.merklisteAbspielen() }
                        .buttonStyle(PillenStil(haupt: true))
                    Button("Zufällig") { zustand.merklisteAbspielen(zufaellig: true) }
                        .buttonStyle(PillenStil())
                    Menu {
                        ForEach(Sortierung.allCases) { s in
                            Button(s.rawValue) { sortierung = s }
                        }
                    } label: {
                        Text("Sortieren: \(sortierung.rawValue) ▾")
                    }
                    .buttonStyle(PillenStil())
                }
            }
        }
        .focusSection()
    }

    private func offen(_ e: Merkeintrag) -> Bool {
        fokus?.hasPrefix("\(e.id)|") ?? false
    }

    private func zeile(_ e: Merkeintrag) -> some View {
        let auf = offen(e)
        return HStack(spacing: 18) {
            Button { spielen(e, .ersetzen) } label: {
                HStack(spacing: 28) {
                    CoverBild(url: zustand.cover(e.albumId, groesse: 200), kante: auf ? 96 : 80, ecke: 8)
                    VStack(alignment: .leading, spacing: 4) {
                        Text(e.titel ?? "—")
                            .font(Schrift.text(auf ? 30 : 28, .semibold))
                            .foregroundStyle(Farben.titel)
                            .lineLimit(1)
                        Text([e.artist, e.album].compactMap { $0 }.joined(separator: " · "))
                            .font(Schrift.text(22))
                            .foregroundStyle(Farben.leise)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 10)
                    if e.dateiFehlt == true {
                        Text("Datei fehlt").font(Schrift.text(20)).foregroundStyle(Farben.orange)
                    }
                    if !auf {
                        Image(systemName: "heart.fill").font(.system(size: 24)).foregroundStyle(Farben.herz)
                    }
                }
            }
            .buttonStyle(ZeilenStil())
            .focused($fokus, equals: "\(e.id)|zeile")
            .contextMenu { aktionen(e) }

            if auf && zustand.steuerungAn {
                if e.albumId != nil && e.nr != nil {
                    Button("Als Nächstes") { spielen(e, .alsNaechstes) }
                        .buttonStyle(PillenStil(klein: true))
                        .focused($fokus, equals: "\(e.id)|naechstes")
                }
                Button("Anhängen") { spielen(e, .anhaengen) }
                    .buttonStyle(PillenStil(klein: true))
                    .focused($fokus, equals: "\(e.id)|anhaengen")
                if let id = e.albumId {
                    NavigationLink(value: Ziel.album(id)) { Text("Zum Album") }
                        .buttonStyle(PillenStil(klein: true))
                        .focused($fokus, equals: "\(e.id)|album")
                }
                Button { zustand.merkenUmschalten(pfad: e.pfad) } label: {
                    Image(systemName: "heart.fill").font(.system(size: 24))
                }
                .buttonStyle(ZeichenStil(kante: 60))
                .focused($fokus, equals: "\(e.id)|herz")
                .accessibilityLabel("Nicht mehr merken")
            }
        }
        .focusSection()
        .animation(.easeOut(duration: 0.15), value: auf)
    }

    @ViewBuilder
    private func aktionen(_ e: Merkeintrag) -> some View {
        Button("Jetzt abspielen") { spielen(e, .ersetzen) }
        if e.albumId != nil && e.nr != nil {
            Button("Als Nächstes") { spielen(e, .alsNaechstes) }
        }
        Button("Anhängen") { spielen(e, .anhaengen) }
        Button("Zu Playlist hinzufügen…") {
            if let a = e.albumId, let nr = e.nr {
                zustand.zuPlaylist(HinzuAuftrag(titel: e.titel ?? "", unter: e.artist, stelle: (a, e.disc ?? 1, nr)))
            } else {
                zustand.zuPlaylist(HinzuAuftrag(titel: e.titel ?? "", unter: e.artist, pfad: e.pfad))
            }
        }
        Button("Nicht mehr merken", role: .destructive) { zustand.merkenUmschalten(pfad: e.pfad) }
    }

    private func spielen(_ e: Merkeintrag, _ modus: Zustand.Modus) {
        if let id = e.albumId, let nr = e.nr {
            zustand.spielen(albumId: id, disc: e.disc, nr: nr, einzeln: true, modus: modus)
        } else if modus == .alsNaechstes {
            zustand.zeige("Für diesen Titel gibt es kein „Als Nächstes“.")
        } else {
            zustand.abspielen(album: e.album, artist: e.artist, titel: e.titel,
                              ersetzen: modus == .ersetzen)
        }
    }
}
