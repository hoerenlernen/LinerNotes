// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  HauptAnsicht.swift
//  Rahmen der App: Reiter wie Apple Music auf tvOS, je Reiter ein
//  eigener Navigationsstapel (Künstler → Album → Künstler …).
//
//  Reiter laut Entwurf: Es läuft · Entdecken · Künstler · Alben · Suchen ·
//  Gemerkt · Einstellungen. „Titel" ist ein Knopf auf Es läuft. Jede Seite
//  öffnet im Stapel des Reiters, von dem aus man sie aufgerufen hat.
//
//  SIRI REMOTE
//  ===========
//  Play/Pause-Taste  -> Wiedergabe umschalten (überall in der App).
//  Wischgesten sind BEWUSST nicht belegt: `onMoveCommand` fängt jede
//  Richtungsbewegung ab, auch die zum Verschieben des Fokus.
//

import SwiftUI

struct HauptAnsicht: View {
    @EnvironmentObject var zustand: Zustand

    /// Startreiter, für Prüfläufe über die UserDefaults setzbar:
    /// `xcrun simctl spawn <udid> defaults write org.linernotes.app reiter -int 2`
    static var startReiter: Int {
        let n = UserDefaults.standard.integer(forKey: "reiter")
        // Startseite ist Entdecken (Entwurf „Main"); 0 = nicht gesetzt.
        return (1...6).contains(n) ? n : (UserDefaults.standard.object(forKey: "reiter") != nil ? 0 : 1)
    }

    var body: some View {
        ZStack {
            Farben.grund.ignoresSafeArea()

            TabView(selection: $zustand.reiter) {
                // Läuft ein anderes Album, zurück zur Wiedergabe-Ansicht: sonst
                // bleibt eine früher über „Zum Album“ geöffnete Albumseite oben
                // liegen und „Es läuft“ zeigt das alte Album ohne Knöpfe
                // (TV-Test 30.11.: Zauberflöte über Wilson Pickett).
                // Mini-Steuerleiste auf allen Reitern außer diesem (volle Bedienung).
                Stapel(reiter: 0, zuruecksetzen: [zustand.jetzt.albumId ?? 0, zustand.gestartet]) { JetztAnsicht() }
                    .tabItem { Text("Now Playing") }.tag(0)
                Stapel(reiter: 1) { EntdeckenAnsicht() }.steuerleiste()
                    .tabItem { Text("Discover") }.tag(1)
                Stapel(reiter: 2) { KuenstlerListeAnsicht() }.steuerleiste()
                    .tabItem { Text("Artists") }.tag(2)
                Stapel(reiter: 3) { AlbenAnsicht() }.steuerleiste()
                    .tabItem { Text("Albums") }.tag(3)
                Stapel(reiter: 4) { SucheAnsicht() }.steuerleiste()
                    .tabItem { Text("Search") }.tag(4)
                Stapel(reiter: 5) { MerklisteAnsicht() }.steuerleiste()
                    .tabItem { Text("Saved") }.tag(5)
                EinstellungenAnsicht().steuerleiste()
                    .tabItem { Text("Settings") }.tag(6)
            }
            .tint(Farben.akzent)

            // Abdunkeln nach langer Pause: auf hellem Grund eine dunkle
            // Decke, nicht nur weniger Deckkraft (die würde weiß bleiben).
            Color.black.opacity(zustand.abgedunkelt ? 0.85 : 0)
                .ignoresSafeArea()
                .allowsHitTesting(false)
                .animation(.easeInOut(duration: 2), value: zustand.abgedunkelt)

            if let meldung = zustand.meldung {
                VStack {
                    Spacer()
                    Hinweisleiste(text: meldung).padding(.bottom, 60)
                }
                .transition(.opacity)
            }

            if !zustand.verbunden {
                VStack {
                    Spacer()
                    HStack {
                        Hinweisleiste(text: String(localized: "No connection to the server – retrying"),
                                      farbe: Farben.orange)
                            .padding(.leading, 80).padding(.bottom, 50)
                        Spacer()
                    }
                }
            }
        }
        .wiedergabeTaste(zustand)
        .sheet(item: $zustand.hinzuAuftrag) { a in
            PlaylistHinzuAnsicht(auftrag: a).environmentObject(zustand).wiedergabeTaste(zustand)
        }
        .onAppear {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                RuheSteuerung.shared.einrichten(zustand)
            }
            // Prüfhook (Simulator): `defaults write org.linernotes.app ruhe -bool YES`
            // startet den Ruhemodus nach 3 s, auch ohne laufende Musik.
            if UserDefaults.standard.bool(forKey: "ruhe") {
                DispatchQueue.main.asyncAfter(deadline: .now() + 3) { zustand.ruheStarten() }
            }
            // Prüfhook (Simulator): `defaults write org.linernotes.app hinzu album:2517`
            if let h = UserDefaults.standard.string(forKey: "hinzu"), h.hasPrefix("album:"),
               let id = Int(h.dropFirst(6)) {
                DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                    zustand.zuPlaylist(HinzuAuftrag(titel: String(localized: "Whole Album"), unter: nil, albumId: id))
                }
            }
        }
        .animation(.easeInOut(duration: 0.25), value: zustand.meldung)
    }
}

/// Navigationsstapel eines Reiters mit den gemeinsamen Zielen.
///
/// Für Prüfläufe im Simulator lässt sich ein Startziel setzen (nur der
/// erste Reiter, nur über die UserDefaults, im Betrieb leer):
/// `xcrun simctl spawn <udid> defaults write org.linernotes.app ziel kuenstler:1075`
struct Stapel<Inhalt: View>: View {
    /// Reiter dieses Stapels (für Sprünge aus Kontextmenüs).
    var reiter: Int
    /// Ändert sich dieser Wert, springt der Stapel an den Anfang zurück.
    var zuruecksetzen: [Int] = []
    @EnvironmentObject var zustand: Zustand
    @ViewBuilder var inhalt: () -> Inhalt
    @State private var pfad: [Ziel] = Stapel.startziel()

    static func startziel() -> [Ziel] {
        guard let roh = UserDefaults.standard.string(forKey: "ziel") else { return [] }
        let teile = roh.split(separator: ":", maxSplits: 1)
        guard teile.count == 2 else { return [] }
        if teile[0] == "genre" { return [.genre(String(teile[1]))] }
        if teile[0] == "playlisten" { return [.playlisten] }
        if teile[0] == "playlist" { return [.playlisten, .playlist(String(teile[1]))] }
        if teile[0] == "suchgruppe" {            // suchgruppe:titel|soul
            let g = teile[1].split(separator: "|", maxSplits: 1)
            return g.count == 2 ? [.suchgruppe(gruppe: String(g[0]), text: String(g[1]))] : []
        }
        guard let id = Int(teile[1]) else { return [] }
        switch teile[0] {
        case "kuenstler": return [.kuenstler(id)]
        case "album":     return [.album(id)]
        case "werk":      return [.werk(id)]
        case "musiker":   return [.musiker(id)]
        case "mitwirkende": return [.album(id), .mitwirkende(albumId: id, trackId: nil, titel: "")]
        default:          return []
        }
    }

    var body: some View {
        NavigationStack(path: $pfad) {
            inhalt()
                .navigationDestination(for: Ziel.self) { ziel in
                    switch ziel {
                    case .kuenstler(let id): KuenstlerAnsicht(kuenstlerId: id)
                    case .album(let id):     AlbumAnsicht(albumId: id)
                    case .werk(let id):      WerkAnsicht(werkId: id)
                    case .genre(let g):      GenreAnsicht(genre: g)
                    case .jahrzehnt(let j):  GenreAnsicht(jahrzehnt: j)
                    case .musiker(let id):   MusikerAnsicht(musikerId: id)
                    case .mitwirkende(let a, let t, let titel):
                        MitwirkendeAnsicht(albumId: a, trackId: t, titel: titel)
                    case .suchgruppe(let g, let text):
                        SuchGruppeAnsicht(gruppe: g, text: text)
                    case .playlisten:        PlaylistenAnsicht()
                    case .playlist(let id):  PlaylistAnsicht(playlistId: id)
                    }
                }
        }
        .onChange(of: zustand.navigiere) { _, ziel in
            guard let ziel, zustand.reiter == reiter else { return }
            pfad.append(ziel)
            zustand.navigiere = nil
        }
        .onChange(of: zuruecksetzen) { alt, neu in
            if !alt.isEmpty, neu != alt, !pfad.isEmpty { pfad = [] }
        }
    }
}
