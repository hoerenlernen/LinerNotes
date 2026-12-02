// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  PlaylistAnsichten.swift
//  Playlisten (Stufe F, Entwürfe „Playlisten", „Playlist", „PlaylistHinzu").
//
//  Gespeichert wird nur in Navidrome; der Server liest und ändert dort.
//  Kein eigener Reiter: Reihe „Deine Playlisten" in Entdecken, „Alle" führt
//  zur Übersicht (Eigene · Von Jarv). Verschieben nur per Kontextmenü.
//  Jede Änderung schickt den zuletzt gesehenen Stand mit; hat sich die
//  Liste inzwischen anderswo geändert, kommt eine Meldung statt einer
//  stillen Überschreibung.
//

import SwiftUI

// MARK: - Bausteine

/// 2×2-Collage aus den ersten vier Alben der Playlist.
struct PlaylistCollage: View {
    @EnvironmentObject var zustand: Zustand
    let coverIds: [Int]
    var kante: CGFloat = 250

    var body: some View {
        let ids = Array(coverIds.prefix(4))
        let halb = kante / 2
        Group {
            if ids.count >= 4 {
                VStack(spacing: 0) {
                    HStack(spacing: 0) { teil(ids[0], halb); teil(ids[1], halb) }
                    HStack(spacing: 0) { teil(ids[2], halb); teil(ids[3], halb) }
                }
            } else if let erstes = ids.first {
                CoverBild(url: zustand.cover(erstes, groesse: Int(kante) * 2), kante: kante, ecke: 0)
            } else {
                Image(systemName: "music.note.list").font(.system(size: kante * 0.3))
                    .foregroundStyle(Farben.leise)
                    .frame(width: kante, height: kante).background(Farben.blatt)
            }
        }
        .frame(width: kante, height: kante)
        .clipShape(RoundedRectangle(cornerRadius: kante > 120 ? 12 : 6))
    }

    private func teil(_ id: Int, _ k: CGFloat) -> some View {
        CoverBild(url: zustand.cover(id, groesse: Int(k) * 2), kante: k, ecke: 0)
    }
}

func playlistZeile(_ p: PlaylistKopf) -> String {
    var teile = [(p.titel ?? 0) == 1 ? String(localized: "1 track") : String(localized: "\(p.titel ?? 0) tracks")]
    if let d = p.dauerS, d > 0 { teile.append(dauerText(d)) }
    return teile.joined(separator: " · ")
}

/// „2 Std. 14 Min." / „48 Min."
func dauerText(_ s: Double) -> String {
    let m = Int((s / 60).rounded())
    return m >= 60 ? String(localized: "\(m / 60) h \(m % 60) min") : String(localized: "\(m) min")
}

struct PlaylistKarte: View {
    let kopf: PlaylistKopf
    var kante: CGFloat = 250

    var body: some View {
        NavigationLink(value: Ziel.playlist(kopf.id)) {
            VStack(alignment: .leading, spacing: 10) {
                PlaylistCollage(coverIds: kopf.coverIds ?? [], kante: kante)
                    .overlay(alignment: .topLeading) {
                        if kopf.vonJarv {
                            Text("Jarv")
                                .font(Schrift.text(18, .bold)).foregroundStyle(Farben.akzentText)
                                .padding(.horizontal, 12).padding(.vertical, 5)
                                .background(Capsule().fill(Farben.grund))
                                .padding(12)
                        }
                    }
                Text(kopf.name).font(Schrift.text(26, .semibold)).foregroundStyle(Farben.titel)
                    .lineLimit(2).frame(width: kante, alignment: .leading)
                Text(playlistZeile(kopf)).font(Schrift.text(21)).foregroundStyle(Farben.leise)
                    .lineLimit(1).frame(width: kante, alignment: .leading)
            }
        }
        .buttonStyle(KartenStil())
    }
}

/// Reihe „Deine Playlisten" in Entdecken.
struct PlaylistenReihe: View {
    @EnvironmentObject var zustand: Zustand
    /// Ohne Playlisten einen Hinweis zeigen statt nichts (Entdecken).
    var leerHinweis = false
    @State private var liste: [PlaylistKopf]?

    var body: some View {
        Group {
            if let l = liste, !l.isEmpty {
                VStack(alignment: .leading, spacing: 22) {
                    HStack(alignment: .firstTextBaseline, spacing: 24) {
                        Abschnitt(titel: String(localized: "Your Playlists"))
                        NavigationLink(value: Ziel.playlisten) { Text("All \(l.count) ›") }
                            .buttonStyle(VerweisStil(groesse: 22))
                    }
                    ScrollView(.horizontal, showsIndicators: false) {
                        LazyHStack(alignment: .top, spacing: 40) {
                            ForEach(l.prefix(12)) { PlaylistKarte(kopf: $0, kante: 220) }
                        }
                        .padding(.vertical, 22).padding(.horizontal, 8)
                    }
                    .padding(.horizontal, -8)
                }
                .focusSection()
            } else if leerHinweis, liste != nil {
                VStack(alignment: .leading, spacing: 18) {
                    Abschnitt(titel: String(localized: "Your Playlists"))
                    Text("No playlists yet – “Add to Playlist…” in a track’s context menu creates one.")
                        .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                        .padding(28).frame(maxWidth: 1200, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: 16).fill(Farben.blatt))
                }
            }
        }
        .task { liste = await zustand.playlistenLaden() ?? [] }
    }
}

/// Namenseingabe (Neu, Umbenennen): Tastatur mit Diktat.
struct NamensFeld: View {
    let titel: String
    @Binding var name: String
    let fertig: (String) -> Void
    @Environment(\.dismiss) private var schliessen

    var body: some View {
        VStack(alignment: .leading, spacing: 28) {
            Text(titel).font(Schrift.titel(48, .bold)).foregroundStyle(Farben.titel)
            TextField("Playlist Name", text: $name)
                .font(Schrift.text(32))
                .onSubmit { abschicken() }
            Text("Dictate the name: hold the microphone button.")
                .font(Schrift.text(22)).foregroundStyle(Farben.leise)
            HStack(spacing: 20) {
                Button("Done") { abschicken() }.buttonStyle(PillenStil(haupt: true))
                    .disabled(name.trimmingCharacters(in: .whitespaces).isEmpty)
                Button("Cancel") { schliessen() }.buttonStyle(PillenStil())
            }
        }
        .padding(80)
        .frame(width: 1100)
        .background(Farben.grund)
    }

    private func abschicken() {
        let n = name.trimmingCharacters(in: .whitespaces)
        guard !n.isEmpty else { return }
        schliessen()
        fertig(n)
    }
}

// MARK: - Übersicht

struct PlaylistenAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var liste: [PlaylistKopf]?
    @State private var nachName = false
    @State private var neuName = ""

    @State private var sortiert = UserDefaults.standard.string(forKey: "liner.playlistSort") ?? "geaendert"

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 44) {
                HStack(alignment: .bottom) {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Discover › Your Playlists").font(Schrift.text(24)).foregroundStyle(Farben.leise)
                        Text("Playlists").font(Schrift.titel(72, .bold)).foregroundStyle(Farben.titel)
                        Text("\(liste?.count ?? 0) playlists · stored in Navidrome")
                            .font(Schrift.text(24)).foregroundStyle(Farben.leise)
                    }
                    Spacer()
                    HStack(spacing: 18) {
                        Button("New Playlist") { neuName = ""; nachName = true }
                            .buttonStyle(PillenStil(haupt: true))
                        Menu {
                            Button("Last Modified") { sortieren("geaendert") }
                            Button("Name") { sortieren("name") }
                        } label: {
                            Text(sortiert == "name" ? String(localized: "Sort: Name ▾") : String(localized: "Sort: Last Modified ▾"))
                        }
                        .buttonStyle(PillenStil())
                    }
                }
                .focusSection()

                if let l = liste {
                    abschnitt(String(localized: "Your Own"), nil, l.filter { !$0.vonJarv })
                    abschnitt(String(localized: "From Jarv"), String(localized: "created automatically, via Siri or chat"), l.filter { $0.vonJarv })
                    if l.isEmpty {
                        Text("No playlists yet.").font(Schrift.text(28)).foregroundStyle(Farben.leise)
                    }
                } else {
                    ProgressView()
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
        .task { await laden() }
        .sheet(isPresented: $nachName) {
            NamensFeld(titel: String(localized: "New Playlist"), name: $neuName) { n in
                Task {
                    if let a = await zustand.neuePlaylist(n, mit: nil), let id = a.id {
                        await laden()
                        zustand.zeige(.playlist(id))
                    }
                }
            }
        }
    }

    @ViewBuilder
    private func abschnitt(_ titel: String, _ quelle: String?, _ l: [PlaylistKopf]) -> some View {
        if !l.isEmpty {
            VStack(alignment: .leading, spacing: 18) {
                Abschnitt(titel: titel, quelle: quelle)
                LazyVGrid(columns: Array(repeating: GridItem(.fixed(250), spacing: 40), count: 6),
                          alignment: .leading, spacing: 44) {
                    ForEach(l) { PlaylistKarte(kopf: $0) }
                }
            }
            .focusSection()
        }
    }

    private func sortieren(_ art: String) {
        sortiert = art
        UserDefaults.standard.set(art, forKey: "liner.playlistSort")
        liste = ordnen(liste ?? [])
    }

    private func ordnen(_ l: [PlaylistKopf]) -> [PlaylistKopf] {
        sortiert == "name"
            ? l.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
            : l.sorted { ($0.stand ?? "") > ($1.stand ?? "") }
    }

    private func laden() async {
        liste = ordnen(await zustand.playlistenLaden() ?? [])
    }
}

// MARK: - Eine Playlist

struct PlaylistAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let playlistId: String
    @State private var seite: PlaylistSeite?
    @State private var geladen = false
    @State private var umbenennen = false
    @State private var neuerName = ""
    @State private var loeschenFragen = false
    @Environment(\.dismiss) private var zurueck

    var body: some View {
        Group {
            if let s = seite {
                HStack(alignment: .top, spacing: 64) {
                    kopf(s).frame(width: 470, alignment: .leading).focusSection()
                    ScrollView {
                        LazyVStack(alignment: .leading, spacing: 4) {
                            ForEach(s.eintraege ?? []) { zeile(s, $0) }
                        }
                        .padding(.vertical, 20).padding(.horizontal, 10)
                    }
                    .focusSection()
                }
                .padding(.horizontal, 96).padding(.top, 30)
            } else if geladen {
                Text("Playlist not found.").font(Schrift.text(30)).foregroundStyle(Farben.leise).padding(96)
            } else {
                ProgressView().padding(120)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Farben.grund)
        .task(id: playlistId) { await laden() }
        .sheet(isPresented: $umbenennen) {
            NamensFeld(titel: String(localized: "Rename"), name: $neuerName) { n in
                Task {
                    if await zustand.playlistBefehl("api/playlist/\(playlistId)/umbenennen",
                                                    ["name": n, "stand": seite?.stand ?? ""]) != nil {
                        zustand.zeige(String(localized: "Renamed to “\(n)”"))
                    }
                    await laden()
                }
            }
        }
        .confirmationDialog("Delete “\(seite?.name ?? "")”?", isPresented: $loeschenFragen, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                Task {
                    if let a = await zustand.playlistBefehl("api/playlist/\(playlistId)/loeschen",
                                                            ["stand": seite?.stand ?? ""]) {
                        zustand.zeige(String(localized: "Deleted – contents backed up (\(a.gesichert ?? "data/geloeschte-playlisten"))"))
                        zurueck()
                    }
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Deletion happens in Navidrome. The contents are backed up on the server first.")
        }
    }

    private func kopf(_ s: PlaylistSeite) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            PlaylistCollage(coverIds: s.coverIds ?? [], kante: 400)
            Text(s.name).font(Schrift.titel(52, .bold)).foregroundStyle(Farben.titel)
                .lineLimit(3).minimumScaleFactor(0.7)
            Text(unterzeile(s)).font(Schrift.text(22)).foregroundStyle(Farben.leise).lineLimit(2)
            if zustand.steuerungAn {
                HStack(spacing: 14) {
                    Button("Play") { zustand.spielen(playlistId: s.id) }
                        .buttonStyle(PillenStil(haupt: true, klein: true)).fixedSize()
                    Button("Shuffle") { zustand.spielen(playlistId: s.id, zufaellig: true) }
                        .buttonStyle(PillenStil(klein: true)).fixedSize()
                    Button("Add to Queue") { zustand.spielen(playlistId: s.id, modus: .anhaengen) }
                        .buttonStyle(PillenStil(klein: true)).fixedSize()
                }
            }
            HStack(spacing: 14) {
                Button("Rename") { neuerName = s.name; umbenennen = true }
                    .buttonStyle(PillenStil(klein: true)).fixedSize()
                Button("Delete…") { loeschenFragen = true }
                    .buttonStyle(PillenStil(klein: true)).fixedSize()
            }
            if s.art == "jarv" {
                Text("Created by Jarv").font(Schrift.text(20)).foregroundStyle(Farben.leise)
            }
        }
    }

    private func unterzeile(_ s: PlaylistSeite) -> String {
        var t = [(s.titel ?? 0) == 1 ? String(localized: "1 track") : String(localized: "\(s.titel ?? 0) tracks")]
        if let d = s.dauerS, d > 0 { t.append(dauerText(d)) }
        if let st = s.stand, st.count >= 10 {
            if let datum = try? Date(String(st.prefix(10)), strategy: .iso8601.year().month().day()) {
                t.append(String(localized: "modified \(datum.formatted(date: .numeric, time: .omitted))"))
            }
        }
        return t.joined(separator: " · ")
    }

    private func zeile(_ s: PlaylistSeite, _ e: PlaylistEintrag) -> some View {
        let letzte = (s.eintraege?.count ?? 1) - 1
        return Button { if zustand.steuerungAn && e.fehlt != true { zustand.spielen(playlistId: s.id, ab: e.index) } } label: {
            HStack(spacing: 20) {
                Text("\(e.index + 1)").font(Schrift.text(22).monospacedDigit()).foregroundStyle(Farben.leise)
                    .frame(width: 44, alignment: .trailing)
                CoverBild(url: zustand.cover(e.albumId, groesse: 120), kante: 60, ecke: 6)
                VStack(alignment: .leading, spacing: 3) {
                    Text(e.titel ?? "—").font(Schrift.text(26, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                    Text([e.artist, e.album].compactMap { $0 }.joined(separator: " · "))
                        .font(Schrift.text(20)).foregroundStyle(Farben.leise).lineLimit(1)
                }
                Spacer(minLength: 0)
                if e.fehlt == true {
                    Text("File missing").font(Schrift.text(20)).foregroundStyle(Farben.orange)
                }
                Text(zeitText(e.dauerS)).font(Schrift.text(21).monospacedDigit()).foregroundStyle(Farben.leise)
            }
        }
        .buttonStyle(ZeilenStil())
        .contextMenu {
            if zustand.steuerungAn && e.fehlt != true {
                Button("Play Now") { zustand.spielen(playlistId: s.id, ab: e.index, einzeln: true) }
                Button("Play Next") { zustand.spielen(playlistId: s.id, ab: e.index, einzeln: true, modus: .alsNaechstes) }
            }
            if e.index > 0 { Button("Move Up") { verschieben(s, e.index, e.index - 1) } }
            if e.index < letzte { Button("Move Down") { verschieben(s, e.index, e.index + 1) } }
            if e.index > 0 { Button("Move to Top") { verschieben(s, e.index, 0) } }
            if let tid = e.trackId {
                Button("Add to Another Playlist…") {
                    zustand.zuPlaylist(HinzuAuftrag(titel: e.titel ?? "", unter: e.artist, trackIds: [tid]))
                }
            }
            if let p = e.pfad { MerkMenue(art: .titel(pfad: p)) }
            if let a = e.albumId { Button("Go to Album") { zustand.zeige(.album(a)) } }
            Button("Remove from Playlist", role: .destructive) { entfernen(s, e) }
        }
    }

    private func verschieben(_ s: PlaylistSeite, _ von: Int, _ nach: Int) {
        Task {
            await zustand.playlistBefehl("api/playlist/\(s.id)/verschieben",
                                         ["von": von, "nach": nach, "stand": s.stand ?? ""])
            await laden()
        }
    }

    private func entfernen(_ s: PlaylistSeite, _ e: PlaylistEintrag) {
        Task {
            var k: [String: Any] = ["index": e.index, "stand": s.stand ?? ""]
            if let t = e.trackId { k["track_id"] = t }
            if await zustand.playlistBefehl("api/playlist/\(s.id)/entfernen", k) != nil {
                zustand.zeige(String(localized: "“\(e.titel ?? String(localized: "Track"))” removed"))
            }
            await laden()
        }
    }

    private func laden() async {
        seite = await zustand.playlistLaden(playlistId)
        geladen = true
    }
}

// MARK: - Zu Playlist hinzufügen

struct PlaylistHinzuAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let auftrag: HinzuAuftrag
    @State private var liste: [PlaylistKopf]?
    @State private var neuOffen = false
    @State private var neuName = ""
    @Environment(\.dismiss) private var schliessen

    var body: some View {
        VStack(alignment: .leading, spacing: 26) {
            VStack(alignment: .leading, spacing: 6) {
                Text("Add to Playlist").font(Schrift.titel(48, .bold)).foregroundStyle(Farben.titel)
                Text([auftrag.titel, auftrag.unter].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(Schrift.text(24)).foregroundStyle(Farben.leise).lineLimit(1)
            }
            Button { neuName = ""; neuOffen = true } label: {
                HStack(spacing: 20) {
                    Image(systemName: "plus").font(.system(size: 30, weight: .semibold))
                        .frame(width: 64, height: 64).background(Circle().fill(Farben.akzentHell))
                        .foregroundStyle(Farben.akzentText)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("New Playlist").font(Schrift.text(27, .semibold)).foregroundStyle(Farben.titel)
                        Text("Dictate the name: hold the microphone button").font(Schrift.text(20)).foregroundStyle(Farben.leise)
                    }
                    Spacer(minLength: 0)
                }
            }
            .buttonStyle(ZeilenStil())

            Text("Recently Used").font(Schrift.text(22, .semibold)).foregroundStyle(Farben.leise)
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 4) {
                    if let l = liste {
                        ForEach(l) { p in zeile(p) }
                    } else {
                        ProgressView()
                    }
                }
                .padding(.horizontal, 10).padding(.vertical, 6)
            }
            .frame(maxHeight: 560)
            Text("Saved in Navidrome. The sync updates the Linn copy.")
                .font(Schrift.text(20)).foregroundStyle(Farben.leise)
        }
        .padding(64)
        .frame(width: 1040)
        .background(Farben.grund)
        .task { liste = await zustand.playlistenLaden(fuer: auftrag) }
        .sheet(isPresented: $neuOffen) {
            NamensFeld(titel: String(localized: "New Playlist"), name: $neuName) { n in
                Task {
                    if await zustand.neuePlaylist(n, mit: auftrag) != nil { schliessen() }
                }
            }
        }
    }

    private func zeile(_ p: PlaylistKopf) -> some View {
        let drin = p.enthaelt ?? 0
        let ganz = auftrag.anzahl.map { drin >= $0 } ?? false
        return Button {
            Task { if await zustand.hinzufuegen(auftrag, zu: p) { schliessen() } }
        } label: {
            HStack(spacing: 20) {
                PlaylistCollage(coverIds: p.coverIds ?? [], kante: 64)
                VStack(alignment: .leading, spacing: 3) {
                    Text(p.name).font(Schrift.text(26, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                    Text(playlistZeile(p)).font(Schrift.text(20)).foregroundStyle(Farben.leise).lineLimit(1)
                }
                Spacer(minLength: 0)
                if drin > 0 {
                    Text(ganz ? String(localized: "already included") : String(localized: "\(drin) already included"))
                        .font(Schrift.text(20, .semibold)).foregroundStyle(Farben.akzent)
                }
            }
        }
        .buttonStyle(ZeilenStil())
    }
}
