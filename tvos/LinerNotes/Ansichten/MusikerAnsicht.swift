// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  MusikerAnsicht.swift
//  Musikerseite (Entwurf „Musiker") und volle Mitwirkenden-Liste (Stufe D).
//
//  Kopf mit Rollen und „Alle Titel abspielen", darunter „Spielt auf"
//  (Alben anderer Künstler mit der Zahl der Titel) und „Oft zusammen mit"
//  (aus den gemeinsamen Credits). Hat die Person eigene Alben, führt ein
//  Knopf zur Künstlerseite – dieselbe ID. Die Angaben stammen aus den
//  Datei-Tags; das steht unten auf der Seite.
//

import SwiftUI

struct MusikerAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let musikerId: Int
    @State private var seite: MusikerSeite?
    @State private var geladen = false

    var body: some View {
        ScrollView {
            if let s = seite {
                VStack(alignment: .leading, spacing: 56) {
                    kopf(s)
                    if !s.spieltAuf.isEmpty { spieltAuf(s) }
                    if !s.oftZusammenMit.isEmpty { partner(s) }
                    Text(quelleText(s))
                        .font(Schrift.text(20)).foregroundStyle(Farben.leise)
                }
                .padding(.horizontal, 96).padding(.vertical, 40)
            } else if geladen {
                Text("Zu dieser Person sind keine Mitwirkungen bekannt.")
                    .font(Schrift.text(30)).foregroundStyle(Farben.leise)
                    .padding(96)
            } else {
                ProgressView().padding(120)
            }
        }
        .background(Farben.grund)
        .task(id: musikerId) {
            seite = await zustand.musikerLaden(musikerId)
            geladen = true
        }
    }

    private func kopf(_ s: MusikerSeite) -> some View {
        HStack(alignment: .center, spacing: 48) {
            Initialen(name: s.name, kante: 220)
            VStack(alignment: .leading, spacing: 14) {
                Text(s.name)
                    .font(Schrift.titel(76, .bold))
                    .foregroundStyle(Farben.titel)
                    .lineLimit(2).minimumScaleFactor(0.6)
                Text(unterzeile(s))
                    .font(Schrift.text(26))
                    .foregroundStyle(Farben.leise)
                    .lineLimit(2)
                HStack(spacing: 18) {
                    if zustand.steuerungAn {
                        Button("Alle Titel abspielen") { zustand.spielen(musikerId: s.id) }
                            .buttonStyle(PillenStil(haupt: true))
                    }
                    if s.kuenstlerseite == true {
                        NavigationLink(value: Ziel.kuenstler(s.id)) { Text("Zur Künstlerseite") }
                            .buttonStyle(PillenStil())
                    }
                }
                .padding(.top, 10)
            }
        }
        .focusSection()
    }

    private func unterzeile(_ s: MusikerSeite) -> String {
        var teile = Array(s.rollen.prefix(3))
        teile.append(s.titel == 1 ? "auf 1 Titel deiner Bibliothek" : "auf \(s.titel) Titeln deiner Bibliothek")
        return teile.joined(separator: " · ")
    }

    private func spieltAuf(_ s: MusikerSeite) -> some View {
        VStack(alignment: .leading, spacing: 22) {
            Abschnitt(titel: "Spielt auf")
            ScrollView(.horizontal, showsIndicators: false) {
                LazyHStack(alignment: .top, spacing: 40) {
                    ForEach(s.spieltAuf) { a in
                        AlbumKarte(karte: a, mitKuenstler: true, zusatz: a.titelMit.map { $0 == 1 ? "1 Titel" : "\($0) Titel" })
                    }
                }
                .padding(.vertical, 24).padding(.horizontal, 8)
            }
            .padding(.horizontal, -8)
        }
        .focusSection()
    }

    private func partner(_ s: MusikerSeite) -> some View {
        VStack(alignment: .leading, spacing: 18) {
            Abschnitt(titel: "Oft zusammen mit", quelle: "aus den gemeinsamen Credits")
            LazyVGrid(columns: Array(repeating: GridItem(.fixed(220), spacing: 30), count: 6),
                      alignment: .leading, spacing: 30) {
                ForEach(s.oftZusammenMit) { p in
                    NavigationLink(value: Ziel.musiker(p.id)) {
                        VStack(spacing: 12) {
                            Initialen(name: p.name, kante: 140)
                            Text(p.name).font(Schrift.text(24, .semibold))
                                .foregroundStyle(Farben.text)
                                .lineLimit(2).multilineTextAlignment(.center)
                            if let r = p.rolle {
                                Text(r).font(Schrift.text(20)).foregroundStyle(Farben.leise).lineLimit(1)
                            }
                        }
                        .frame(width: 220)
                    }
                    .buttonStyle(KartenStil())
                }
            }
        }
        .focusSection()
    }

    private func quelleText(_ s: MusikerSeite) -> String {
        let q = (s.quellen ?? []).joined(separator: ", ")
        return q.isEmpty ? "Quelle: Datei-Tags" : "Quelle: Datei-Tags (\(q)). Gleichnamige Personen sind bis zum MusicBrainz-Abgleich nicht unterscheidbar."
    }
}

/// Volle Liste der Mitwirkenden eines Titels oder Albums, nach Gruppe.
struct MitwirkendeAnsicht: View {
    @EnvironmentObject var zustand: Zustand
    let albumId: Int
    let trackId: Int?
    let titel: String
    @State private var liste: MitwirkendenListe?
    @State private var geladen = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 40) {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Mitwirkende")
                        .font(Schrift.titel(56, .bold)).foregroundStyle(Farben.titel)
                    if !titel.isEmpty {
                        Text(titel).font(Schrift.text(28)).foregroundStyle(Farben.leise).lineLimit(1)
                    }
                }
                if let l = liste {
                    ForEach(l.gruppen) { g in
                        VStack(alignment: .leading, spacing: 16) {
                            Abschnitt(titel: g.titel)
                            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 24), count: 3),
                                      alignment: .leading, spacing: 18) {
                                ForEach(g.personen) { p in
                                    NavigationLink(value: Ziel.musiker(p.id)) {
                                        VStack(alignment: .leading, spacing: 4) {
                                            Text(p.name).font(Schrift.text(26, .semibold))
                                                .foregroundStyle(Farben.titel).lineLimit(1)
                                            Text(p.rollen.joined(separator: ", ")).font(Schrift.text(21))
                                                .foregroundStyle(Farben.leise).lineLimit(2)
                                        }
                                        .frame(maxWidth: .infinity, alignment: .leading)
                                        .padding(.horizontal, 20).padding(.vertical, 12)
                                    }
                                    .buttonStyle(ZeilenStil())
                                }
                            }
                        }
                        .focusSection()
                    }
                    Text("Quelle: Datei-Tags (\(quellen(l))). Rollen übersetzt, Unbekanntes wie getaggt.")
                        .font(Schrift.text(20)).foregroundStyle(Farben.leise)
                } else if geladen {
                    Text("Keine Mitwirkenden bekannt.").font(Schrift.text(28)).foregroundStyle(Farben.leise)
                } else {
                    ProgressView()
                }
            }
            .padding(.horizontal, 96).padding(.vertical, 40)
        }
        .background(Farben.grund)
        .task {
            liste = await zustand.mitwirkendeLaden(albumId: albumId, trackId: trackId)
            geladen = true
        }
    }

    private func quellen(_ l: MitwirkendenListe) -> String {
        var q: [String] = []
        for g in l.gruppen { for p in g.personen { for x in p.quellen ?? [] where !q.contains(x) { q.append(x) } } }
        return q.joined(separator: ", ")
    }
}
