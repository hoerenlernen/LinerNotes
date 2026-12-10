// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  Einstellungen.swift
//  Serveradresse, dauerhaft gespeichert.
//

import Foundation
import SwiftUI

enum Einstellungen {
    /// Neutraler Standardwert. Die eigene Adresse wird beim ersten Start
    /// unter „Einstellungen" eingetragen und liegt danach in den
    /// UserDefaults des Geräts – nicht im Quelltext.
    ///
    /// Hier steht bewusst KEINE echte Adresse. Auf einem Fernseher ist
    /// „localhost" zwar nie richtig, aber eine Heimnetz-Adresse im Repo
    /// wäre schlechter: Sie gehört zur Anlage, nicht zum Programm. Zwei
    /// Wege führen zur richtigen Adresse:
    ///
    ///   * einmalig im Gerät unter „Einstellungen" eintragen, oder
    ///   * beim Start übergeben:
    ///     `xcrun devicectl device process launch --device <UDID> \
    ///        --terminate-existing org.linernotes.app -- --server http://host:5060`
    ///
    /// Läuft der Server unter HTTPS mit gültigem Zertifikat, braucht es
    /// keine ATS-Ausnahme. Für eine reine HTTP-Adresse im Heimnetz muss
    /// in der Info-Konfiguration eine Ausnahme gesetzt werden.
    static let standardAdresse = URL(string: "http://localhost:5060")!

    private static let schluessel = "liner.serverAdresse"

    /// Darstellung: "system" (Standard, folgt tvOS inkl. „Automatisch"
    /// nach Tageszeit), "hell" oder "dunkel". Gelesen per @AppStorage.
    static let darstellungSchluessel = "liner.darstellung"

    /// „Am häufigsten gehört" als Sortierung anbieten (Standard: ja).
    static let haeufigSchluessel = "liner.haeufigZeigen"

    /// Name für die Begrüßung auf Entdecken (leer = ohne Namen). Nur auf
    /// diesem Gerät, geht nicht an den Server.
    static let nameSchluessel = "liner.name"

    /// Nach „Abspielen“: "jetzt" (Standard, zu „Es läuft“ wechseln) oder "bleiben".
    static let nachAbspielenSchluessel = "liner.nachAbspielen"

    /// Ruhemodus (Stufe H): "aus", "cover" oder "notes" (Standard: Cover mit Liner Notes).
    static let ruheModusSchluessel = "liner.ruheModus"
    /// Minuten ohne Eingabe, bis der Ruhemodus startet (1/3/5/10, Standard 3).
    static let ruheNachSchluessel = "liner.ruheNach"
    /// Minuten Pause, bis abgedunkelt wird (5/15/30, Standard 15).
    static let pauseDunkelSchluessel = "liner.pauseDunkel"

    static var ruheModus: String { UserDefaults.standard.string(forKey: ruheModusSchluessel) ?? "notes" }
    static var ruheNachMinuten: Int {
        let n = UserDefaults.standard.integer(forKey: ruheNachSchluessel)
        return [1, 3, 5, 10].contains(n) ? n : 3
    }
    static var pauseDunkelMinuten: Int {
        let n = UserDefaults.standard.integer(forKey: pauseDunkelSchluessel)
        return [5, 15, 30].contains(n) ? n : 15
    }

    static func farbschema(_ wert: String) -> ColorScheme? {
        switch wert {
        case "hell":   return .light
        case "dunkel": return .dark
        default:       return nil
        }
    }

    static var serverAdresse: String {
        get {
            UserDefaults.standard.string(forKey: schluessel)
                ?? standardAdresse.absoluteString
        }
        set { UserDefaults.standard.set(newValue, forKey: schluessel) }
    }

    /// Übernimmt eine beim Start übergebene Adresse dauerhaft.
    ///
    /// Gelesen wird direkt aus `CommandLine.arguments` – der Umweg über
    /// die Argument-Domäne der UserDefaults hat auf dem Gerät nicht
    /// gegriffen (der Schlüssel enthält einen Punkt, und die Domäne wird
    /// nur für den laufenden Prozess gefüllt).
    ///
    /// Gebraucht nach einer Neuinstallation: Eine geänderte Bundle-ID
    /// bedeutet neue UserDefaults, und eine URL mit der Fernbedienung
    /// einzutippen ist mühsam.
    ///
    ///   xcrun devicectl device process launch --device <id> \\
    ///     --terminate-existing org.linernotes.app -- --server https://host
    static func startargumentUebernehmen() {
        let argumente = CommandLine.arguments
        guard let i = argumente.firstIndex(where: { $0 == "--server" || $0 == "-server" }),
              i + 1 < argumente.count
        else { return }
        let wert = argumente[i + 1].trimmingCharacters(in: .whitespaces)
        guard !wert.isEmpty, let url = URL(string: wert), url.scheme != nil
        else { return }
        UserDefaults.standard.set(wert, forKey: schluessel)
        // Sofort schreiben: stürzt die App später ab, ist die Adresse
        // trotzdem gesichert.
        UserDefaults.standard.synchronize()
    }
}
