// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  LinerNotesApp.swift
//  Einstieg der App.
//

import SwiftUI

@main
struct LinerNotesApp: App {
    @StateObject private var zustand = Zustand()
    @AppStorage(Einstellungen.darstellungSchluessel) private var darstellung = "system"

    init() {
        // Eine beim Start übergebene Serveradresse festschreiben, bevor
        // der Zustand sie liest.
        Einstellungen.startargumentUebernehmen()
    }
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            HauptAnsicht()
                .environmentObject(zustand)
                .preferredColorScheme(Einstellungen.farbschema(darstellung))
                .onAppear { zustand.starten() }
                .onChange(of: phase) { _, neu in
                    // Im Hintergrund keine offene Verbindung halten – das
                    // Apple TV schläft sonst mit laufendem Strom ein.
                    if neu == .active { zustand.starten() }
                    else if neu == .background { zustand.beenden() }
                }
        }
    }
}
