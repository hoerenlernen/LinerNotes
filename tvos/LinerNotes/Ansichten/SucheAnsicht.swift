// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  SucheAnsicht.swift
//  Suche über die Bibliothek und „Zuletzt gehört".
//
//  Heute: Treffer nach Album gruppiert; der Treffer führt zur Albumseite,
//  der Künstlername zur Künstlerseite. Die gegliederte Suche (Künstler,
//  Alben, Titel, Mitwirkende) nach dem Entwurf „Suche" folgt mit Stufe E.
//

import SwiftUI

struct SucheAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    @State private var text = ""

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 30) {
                Text("Suchen")
                    .font(Schrift.titel(72))
                    .foregroundStyle(Farben.titel)

                HStack(spacing: 16) {
                    TextField("Künstler, Album oder Titel", text: $text)
                        .font(Schrift.text(32))
                        .onChange(of: text) { _, neu in zustand.suchen(neu) }
                    if !text.isEmpty {
                        Button {
                            text = ""
                            zustand.suchen("")
                        } label: {
                            Image(systemName: "xmark").font(.system(size: 28))
                        }
                        .buttonStyle(ZeichenStil(kante: 72))
                        .accessibilityLabel("Suche löschen")
                    }
                }
                .focusSection()

                if !zustand.suchhinweis.isEmpty {
                    Text(zustand.suchhinweis)
                        .font(Schrift.text(24))
                        .foregroundStyle(Farben.leise)
                }

                ForEach(zustand.suchtreffer) { t in
                    zeile(albumId: t.albumId, album: t.album, artist: t.artist,
                          kuenstlerId: t.kuenstlerId, unter: "\(t.anzahl ?? 0) passende Titel")
                }

                if !zustand.verlauf.isEmpty {
                    Abschnitt(titel: "Zuletzt gehört").padding(.top, 24)
                    ForEach(zustand.verlauf) { v in
                        zeile(albumId: v.albumId, album: v.album, artist: v.artist,
                              kuenstlerId: v.kuenstlerId, unter: v.quelle.map { "über \($0)" })
                    }
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 30)
        }
        .background(Farben.grund)
    }

    private func zeile(albumId: Int?, album: String?, artist: String?,
                       kuenstlerId: Int?, unter: String?) -> some View {
        HStack(spacing: 20) {
            Group {
                if let albumId {
                    NavigationLink(value: Ziel.album(albumId)) { inhalt(albumId, album, artist, unter) }
                } else {
                    Button { zustand.abspielen(album: album, artist: artist) } label: {
                        inhalt(albumId, album, artist, unter)
                    }
                }
            }
            .buttonStyle(ZeilenStil())
            .contextMenu {
                if zustand.steuerungAn {
                    Button("Abspielen") { abspielen(albumId, album, artist, .ersetzen) }
                    Button("Als Nächstes") { abspielen(albumId, album, artist, .alsNaechstes) }
                    Button("Anhängen") { abspielen(albumId, album, artist, .anhaengen) }
                }
            }
            if let kuenstlerId, let artist {
                NavigationLink(value: Ziel.kuenstler(kuenstlerId)) { Text("\(artist) ›") }
                    .buttonStyle(VerweisStil(groesse: 24))
            }
            if zustand.steuerungAn {
                Button("Abspielen") { abspielen(albumId, album, artist, .ersetzen) }
                    .buttonStyle(PillenStil(klein: true))
            }
        }
        .focusSection()
    }

    private func inhalt(_ albumId: Int?, _ album: String?, _ artist: String?, _ unter: String?) -> some View {
        HStack(spacing: 24) {
            CoverBild(url: zustand.cover(albumId, groesse: 200), kante: 96, ecke: 8)
            VStack(alignment: .leading, spacing: 4) {
                Text(album ?? "—")
                    .font(Schrift.text(28, .semibold)).foregroundStyle(Farben.titel).lineLimit(1)
                Text([artist, unter].compactMap { $0 }.joined(separator: " · "))
                    .font(Schrift.text(22)).foregroundStyle(Farben.leise).lineLimit(1)
            }
            Spacer(minLength: 0)
        }
    }

    private func abspielen(_ albumId: Int?, _ album: String?, _ artist: String?, _ modus: Zustand.Modus) {
        if let albumId {
            zustand.spielen(albumId: albumId, modus: modus)
        } else if modus == .alsNaechstes {
            zustand.zeige("Für diesen Treffer gibt es kein „Als Nächstes“.")
        } else {
            zustand.abspielen(album: album, artist: artist, ersetzen: modus == .ersetzen)
        }
    }
}
