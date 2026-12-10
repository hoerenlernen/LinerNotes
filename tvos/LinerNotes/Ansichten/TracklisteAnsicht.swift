// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  TracklisteAnsicht.swift
//  Titelliste: die Warteschlange des Linn (was als Nächstes kommt, etwa
//  nach „Mix ab hier“) oder die Titel des laufenden Albums mit
//  Werkgruppierung. Steht Fremdes in der Warteschlange, öffnet sie dort.
//
//  Auswahl springt in der Warteschlange zu diesem Titel. Enthält die
//  Warteschlange ihn nicht, sagt der Server das – ungefragt etwas
//  einzureihen wäre eine Überraschung.
//

import SwiftUI

struct TracklisteAnsicht: View {
    @EnvironmentObject var zustand: Zustand

    private var inhalt: Jetzt { zustand.jetzt }
    private var tracks: [Track] { inhalt.tracks ?? inhalt.zuletzt?.tracks ?? [] }
    private var werke: Werke? { inhalt.werke ?? inhalt.zuletzt?.werke }

    private enum Ansicht { case warteschlange, album }
    @State private var ansicht: Ansicht = .album
    @State private var schlange: [WarteEintrag]?
    @State private var gewaehlt = false

    var body: some View {
        ScrollViewReader { blick in
            ScrollView {
                VStack(alignment: .leading, spacing: 30) {
                    if let s = schlange, !s.isEmpty {
                        HStack(spacing: 18) {
                            Button("Up Next") { ansicht = .warteschlange }
                                .buttonStyle(PillenStil(haupt: ansicht == .warteschlange))
                            Button("Album") { ansicht = .album }
                                .buttonStyle(PillenStil(haupt: ansicht == .album))
                        }
                        .focusSection()
                    }
                    if ansicht == .warteschlange, let s = schlange, !s.isEmpty {
                        warteschlange(s)
                    } else {
                        albumListe
                    }
                }
                .padding(.horizontal, 80).padding(.vertical, 50)
            }
            .background(Farben.grund)
            .task { await schlangeLaden(blick) }
            .onChange(of: inhalt.aktuellerPfad) { _, neu in
                Task { await schlangeLaden(blick) }
                // Den laufenden Titel in den Blick holen.
                if let neu, ansicht == .album { withAnimation { blick.scrollTo(neu, anchor: .center) } }
            }
        }
    }

    /// Erstes Laden entscheidet die Ansicht: Warteschlange, wenn darin etwas
    /// anderes steht als das laufende Album.
    private func schlangeLaden(_ blick: ScrollViewProxy) async {
        guard let s = await zustand.warteschlangeLaden() else { return }
        schlange = s
        if !gewaehlt {
            gewaehlt = true
            let album = inhalt.albumId
            if s.contains(where: { $0.albumId == nil || $0.albumId != album }) { ansicht = .warteschlange }
        }
        if ansicht == .warteschlange, let l = s.first(where: { $0.laeuft }) {
            withAnimation { blick.scrollTo("w\(l.id)", anchor: .center) }
        }
    }

    // MARK: Warteschlange

    private func warteschlange(_ s: [WarteEintrag]) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Up Next").font(Schrift.titel(56, .bold)).foregroundStyle(Farben.titel)
            ForEach(s) { e in
                Button { zustand.zuEintrag(e) } label: {
                    HStack(spacing: 22) {
                        VStack(alignment: .leading, spacing: 4) {
                            HStack(spacing: 12) {
                                Text(e.titel)
                                    .font(Schrift.text(28, e.laeuft ? .semibold : .regular))
                                    .foregroundStyle(e.laeuft ? Farben.akzent : Farben.text)
                                    .lineLimit(1)
                                if e.laeuft { LaeuftZeichen(spielt: inhalt.spieltAb) }
                            }
                            Text([e.artist, e.album].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                                .font(Schrift.text(22)).foregroundStyle(Farben.leise).lineLimit(1)
                        }
                        Spacer(minLength: 12)
                        Text(zeitText(e.dauerS))
                            .font(Schrift.text(22).monospacedDigit())
                            .foregroundStyle(Farben.leise)
                            .frame(width: 92, alignment: .trailing)
                    }
                }
                .buttonStyle(ZeilenStil())
                .id("w\(e.id)")
            }
        }
    }

    // MARK: Album

    @ViewBuilder
    private var albumListe: some View {
                    Text(inhalt.album ?? inhalt.zuletzt?.album ?? String(localized: "Track"))
                        .font(Schrift.titel(56, .bold))
                        .foregroundStyle(Farben.titel)

                    if tracks.isEmpty {
                        Text("There is no track list for this source.")
                            .font(.system(size: 30))
                            .foregroundStyle(Farben.still)
                    } else if let gruppen = werke?.gruppen, !gruppen.isEmpty {
                        ForEach(gruppen) { gruppe in
                            VStack(alignment: .leading, spacing: 14) {
                                if let werk = gruppe.werk {
                                    Text(werk)
                                        .font(.system(size: 28, weight: .medium))
                                        .foregroundStyle(Farben.akzentText)
                                        .padding(.top, 10)
                                }
                                ForEach(gruppe.tracks) { t in zeile(t) }
                            }
                        }
                    } else {
                        ForEach(tracks) { t in zeile(t) }
                    }
    }

    /// Nutzt dieselbe Zeile wie die übrige App: Play-Zeichen beim Fokus,
    /// Lautsprecher beim laufenden Titel, Herz wenn gemerkt. Auf tvOS ist
    /// einer Zeile sonst nicht anzusehen, dass sie etwas tut.
    private func zeile(_ t: Track) -> some View {
        TitelZeile(track: t,
                   laeuft: t.pfad != nil && t.pfad == inhalt.aktuellerPfad,
                   gemerkt: (inhalt.favoriten ?? []).contains(t.pfad ?? ""),
                   spielt: inhalt.spieltAb,
                   merken: t.pfad.map { pfad in { zustand.merkenUmschalten(pfad: pfad) } }) {
            zustand.zuTitel(t)
        }
        .contextMenu {
            if let pfad = t.pfad {
                MerkMenue(art: .titel(pfad: pfad))
                Button("Add to Playlist…") {
                    zustand.zuPlaylist(HinzuAuftrag(titel: t.titel ?? t.beschriftung, unter: inhalt.artist, pfad: pfad))
                }
            }
        }
        .id(t.pfad ?? t.id)
    }
}
