// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  Bausteine.swift
//  Wiederkehrende Bauteile der Oberfläche.
//
//  Gestaltung nach den Entwürfen (Design-LinerNotes, 28.11.2026): hell,
//  ruhig, für 2,5–3 m Abstand. Funktion wie Roon beim Suchen und Finden,
//  Bedienung wie Apple Music auf tvOS. Fokus: das Ziel hebt sich
//  (Skalierung und Schatten), der aktive Knopf trägt den Akzent.
//  Überschriften in New York (Systemschrift .serif), Text in SF.
//

import SwiftUI

/// Alle Farben als Paare hell/dunkel im Asset-Katalog (Assets.xcassets/
/// Farben). Hell = abgestimmter Entwurf, dunkel = Indigo-Variante aus der
/// ersten Entwurfsrunde. Welche gilt, entscheidet die Darstellung
/// (Einstellungen: System · Hell · Dunkel).
enum Farben {
    static let grund      = Color("Grund")
    /// Flächen (Knöpfe, fokussierte Zeilen).
    static let blatt      = Color("Blatt")
    /// Zweite Fläche (Leisten, Fortschrittsspur).
    static let blatt2     = Color("Blatt2")
    static let linie      = Color("Linie")
    /// Fließtext.
    static let text       = Color("Text")
    /// Überschriften.
    static let titel      = Color("Titel")
    /// Sekundärtext.
    static let leise      = Color("Leise")
    static let still      = Color("Leise")
    /// Akzent und Fokus: aktiver Reiter, Hauptknöpfe, Fokusrahmen.
    static let akzent     = Color("Akzent")
    /// Schrift und Zeichen auf Akzentfläche (hell: weiß, dunkel: Indigo).
    static let aufAkzent  = Color("AufAkzent")
    static let akzentHell = Color("AkzentHell")
    static let akzentText = Color("AkzentText")
    static let gruen      = Color("Gruen")
    static let orange     = Color("Orange")
    static let rot        = Color("Rot")
    static let herz       = Color("Akzent")
    static let schatten   = Color("Schatten")
}

extension Color {
    init(hex: UInt32) {
        self.init(red: Double((hex >> 16) & 0xff) / 255,
                  green: Double((hex >> 8) & 0xff) / 255,
                  blue: Double(hex & 0xff) / 255)
    }
}

enum Schrift {
    static func titel(_ groesse: CGFloat, _ gewicht: Font.Weight = .semibold) -> Font {
        .system(size: groesse, weight: gewicht, design: .serif)
    }
    static func text(_ groesse: CGFloat, _ gewicht: Font.Weight = .regular) -> Font {
        .system(size: groesse, weight: gewicht)
    }
}

/// Zeitangabe als m:ss bzw. h:mm:ss.
func zeitText(_ sekunden: Double?) -> String {
    guard let s = sekunden, s.isFinite, s >= 0 else { return "" }
    let ganz = Int(s.rounded())
    let (st, mi, se) = (ganz / 3600, (ganz % 3600) / 60, ganz % 60)
    return st > 0 ? String(format: "%d:%02d:%02d", st, mi, se)
                  : String(format: "%d:%02d", mi, se)
}

/// Dauer für Kopfzeilen: „39 Min" bzw. „1 Std 12 Min".
func dauerText(_ sekunden: Double?) -> String? {
    guard let s = sekunden, s > 0 else { return nil }
    let min = Int((s / 60).rounded())
    return min >= 60 ? String(localized: "\(min / 60) h \(min % 60) min") : String(localized: "\(min) min")
}

/// Format wie „16 Bit / 44,1 kHz".
func formatText(bits: Int?, rate: Int?) -> String? {
    guard let bits, let rate, rate > 0 else { return nil }
    let khz = Double(rate) / 1000
    // Dezimalzeichen nach Systemsprache (44,1 / 44.1).
    let zahl = khz.formatted(.number.precision(.fractionLength(khz == khz.rounded() ? 0 : 1)))
    return String(localized: "\(bits) bit / \(zahl) kHz")
}

// MARK: - Plaketten

/// Kleine Angabe: Format, Bitperfekt, DR.
struct Plakette: View {
    enum Art { case rahmen, akzent, flaeche }
    var text: String
    var art: Art = .rahmen

    var body: some View {
        Text(text)
            .font(Schrift.text(22, art == .akzent ? .semibold : .regular))
            .foregroundStyle(art == .akzent ? Farben.akzentText : Farben.text)
            .padding(.horizontal, 18).padding(.vertical, 10)
            .background(RoundedRectangle(cornerRadius: 10)
                .fill(art == .akzent ? Farben.akzentHell : (art == .flaeche ? Farben.blatt : .clear)))
            .overlay(RoundedRectangle(cornerRadius: 10)
                .stroke(art == .rahmen ? Farben.linie : .clear, lineWidth: 2))
    }
}

// MARK: - Cover

/// Cover mit Platzhalter. Der Platz bleibt reserviert, damit das Layout
/// beim Nachladen nicht springt.
struct CoverBild: View {
    var url: URL?
    var kante: CGFloat
    var ecke: CGFloat = 12
    var platzhalter: String? = nil

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: ecke).fill(Farben.blatt2)
            if let url {
                AsyncImage(url: url) { phase in
                    switch phase {
                    case .success(let bild):
                        bild.resizable().aspectRatio(contentMode: .fill)
                    case .failure:
                        ersatz
                    default:
                        ProgressView().tint(Farben.leise)
                    }
                }
            } else {
                ersatz
            }
        }
        .frame(width: kante, height: kante)
        .clipShape(RoundedRectangle(cornerRadius: ecke))
        // Ohne diese Kennung behält SwiftUI die bestehende AsyncImage-View
        // bei, wenn sich nur die Adresse ändert – beim Albumwechsel blieb
        // dadurch das vorige Cover stehen.
        .id(url?.absoluteString ?? "leer")
    }

    @ViewBuilder private var ersatz: some View {
        if let platzhalter, !platzhalter.isEmpty {
            Text(platzhalter)
                .font(Schrift.titel(kante * 0.12))
                .foregroundStyle(Farben.leise)
                .multilineTextAlignment(.center)
                .padding(kante * 0.08)
        } else {
            Image(systemName: "music.note")
                .font(.system(size: kante * 0.25))
                .foregroundStyle(Farben.leise)
        }
    }
}

/// Runde Kennung mit Initialen (Künstler ohne Bild).
struct Initialen: View {
    var name: String
    var kante: CGFloat

    var body: some View {
        Text(kurz)
            .font(Schrift.titel(kante * 0.34))
            .foregroundStyle(Farben.akzentText)
            .frame(width: kante, height: kante)
            .background(Circle().fill(Farben.akzentHell))
    }

    private var kurz: String {
        let woerter = name.split(separator: " ").filter { $0.first?.isLetter == true || $0.first?.isNumber == true }
        let teile = woerter.prefix(2).compactMap { $0.first.map(String.init) }
        return teile.isEmpty ? String(name.prefix(1)) : teile.joined().uppercased()
    }
}

// MARK: - Fortschritt

/// Fortschrittsbalken ohne Bedienfunktion.
struct Fortschritt: View {
    var position: Double
    var dauer: Double?
    /// Mittig unter dem Balken (Es läuft: Format · bitperfekt · DR).
    var mitte: String? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            GeometryReader { raum in
                ZStack(alignment: .leading) {
                    Capsule().fill(Farben.blatt2)
                    Capsule().fill(Farben.akzent)
                        .frame(width: max(0, raum.size.width * anteil))
                }
            }
            .frame(height: 8)
            HStack {
                Text(zeitText(position))
                Spacer()
                if let mitte, !mitte.isEmpty { Text(mitte).lineLimit(1); Spacer() }
                if let dauer, dauer > 0 { Text(zeitText(dauer)) }
            }
            .font(Schrift.text(22).monospacedDigit())
            .foregroundStyle(Farben.leise)
        }
    }

    private var anteil: Double {
        guard let d = dauer, d > 0 else { return 0 }
        return min(1, max(0, position / d))
    }
}

/// Kurze Meldung über allem.
struct Hinweisleiste: View {
    var text: String
    var farbe: Color = Farben.text

    var body: some View {
        Text(text)
            .font(Schrift.text(26, .medium))
            .foregroundStyle(farbe)
            .padding(.horizontal, 30).padding(.vertical, 18)
            .background(Capsule().fill(Farben.grund))
            .overlay(Capsule().stroke(Farben.linie, lineWidth: 2))
            .shadow(color: Farben.schatten.opacity(0.18), radius: 24, y: 12)
    }
}

/// Abschnittsüberschrift mit optionaler Quellenangabe.
struct Abschnitt: View {
    var titel: String
    var quelle: String? = nil

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 20) {
            Text(titel)
                .font(Schrift.titel(38))
                .foregroundStyle(Farben.titel)
            if let quelle {
                Text(quelle)
                    .font(Schrift.text(20))
                    .foregroundStyle(Farben.leise)
            }
        }
    }
}

// MARK: - Fokusstile

/// Pillenknopf. `haupt` = Akzentfläche, sonst helle Fläche.
struct PillenStil: ButtonStyle {
    var haupt = false
    var klein = false
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Schrift.text(klein ? 22 : 26, .semibold))
            .foregroundStyle(haupt || fokussiert ? Farben.aufAkzent : Farben.text)
            .padding(.horizontal, klein ? 24 : 32).padding(.vertical, klein ? 14 : 18)
            .background(Capsule().fill(haupt || fokussiert ? Farben.akzent : Farben.blatt))
            .scaleEffect(fokussiert ? 1.08 : 1)
            .shadow(color: Farben.schatten.opacity(fokussiert ? 0.25 : 0), radius: 18, y: 10)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

/// Runder Symbolknopf (Transport, Lautstärke, Herz).
struct ZeichenStil: ButtonStyle {
    var haupt = false
    var kante: CGFloat = 88
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundStyle(haupt || fokussiert ? Farben.aufAkzent : Farben.text)
            .frame(width: kante, height: kante)
            .background(Circle().fill(haupt || fokussiert ? Farben.akzent : Farben.blatt))
            .scaleEffect(fokussiert ? 1.1 : 1)
            .shadow(color: Farben.schatten.opacity(fokussiert ? 0.25 : 0), radius: 18, y: 10)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

/// Karte (Album, Künstler): hebt sich beim Fokus.
struct KartenStil: ButtonStyle {
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(fokussiert ? 1.08 : 1)
            .shadow(color: Farben.schatten.opacity(fokussiert ? 0.22 : 0), radius: 26, y: 16)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
            .opacity(configuration.isPressed ? 0.85 : 1)
    }
}

/// Listenzeile: helle Fläche, Akzentrahmen, leichte Vergrößerung.
struct ZeilenStil: ButtonStyle {
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .padding(.vertical, 14)
            .padding(.horizontal, 24)
            .background(RoundedRectangle(cornerRadius: 14)
                .fill(fokussiert ? Farben.blatt : Color.clear))
            .overlay(RoundedRectangle(cornerRadius: 14)
                .stroke(fokussiert ? Farben.akzent : Color.clear, lineWidth: 4))
            .scaleEffect(fokussiert ? 1.015 : 1)
            .shadow(color: Farben.schatten.opacity(fokussiert ? 0.18 : 0), radius: 18, y: 10)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

/// Textverweis (Künstlername ›): Akzentfarbe, beim Fokus unterlegt.
struct VerweisStil: ButtonStyle {
    var groesse: CGFloat = 34
    /// Textfarbe statt Akzent (Album-Zeile und Mitwirkende in „Es läuft“).
    var neutral = false
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Schrift.text(groesse, neutral ? .regular : .semibold))
            .foregroundStyle(fokussiert ? Farben.aufAkzent : (neutral ? Farben.text : Farben.akzent))
            .padding(.horizontal, 16).padding(.vertical, 6)
            .background(Capsule().fill(fokussiert ? Farben.akzent : .clear))
            .scaleEffect(fokussiert ? 1.05 : 1)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
    }
}

/// Animiertes Zeichen hinter dem laufenden Titel: bewegt sich, solange
/// er spielt, steht still bei Pause.
struct LaeuftZeichen: View {
    var spielt: Bool

    var body: some View {
        Image(systemName: "waveform")
            .font(.system(size: 24, weight: .semibold))
            .foregroundStyle(Farben.akzent)
            .symbolEffect(.variableColor.iterative.reversing, isActive: spielt)
            .accessibilityLabel(spielt ? String(localized: "playing") : "pausiert")
    }
}

/// Herz als eigener Knopf am Zeilenende (mit Wisch nach rechts erreichbar).
struct HerzKnopf: View {
    var an: Bool
    var tun: () -> Void

    var body: some View {
        Button(action: tun) {
            Image(systemName: an ? "heart.fill" : "heart")
                .font(.system(size: 24))
        }
        .buttonStyle(HerzStil(an: an))
        .accessibilityLabel(an ? String(localized: "Remove from Favourites") : String(localized: "Add to Favourites"))
    }
}

struct HerzStil: ButtonStyle {
    var an: Bool
    @Environment(\.isFocused) private var fokussiert: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundStyle(fokussiert ? Farben.aufAkzent : (an ? Farben.herz : Farben.leise))
            .frame(width: 60, height: 60)
            .background(Circle().fill(fokussiert ? Farben.akzent : .clear))
            .scaleEffect(fokussiert ? 1.12 : 1)
            .shadow(color: Farben.schatten.opacity(fokussiert ? 0.25 : 0), radius: 14, y: 8)
            .animation(.easeOut(duration: 0.15), value: fokussiert)
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

/// Eine Titelzeile (Trackliste des laufenden Albums).
struct TitelZeile: View {
    var track: Track
    var laeuft: Bool
    var gemerkt: Bool
    var spielt: Bool = true
    var merken: (() -> Void)? = nil
    var tun: () -> Void

    var body: some View {
        HStack(spacing: 12) {
            Button(action: tun) {
                HStack(spacing: 22) {
                    Text(track.nr.map(String.init) ?? "")
                        .font(Schrift.text(24).monospacedDigit())
                        .foregroundStyle(Farben.leise)
                        .frame(width: 46, alignment: .trailing)
                    Text(track.beschriftung)
                        .font(Schrift.text(28, laeuft ? .semibold : .regular))
                        .foregroundStyle(laeuft ? Farben.akzent : Farben.text)
                        .lineLimit(1)
                    if laeuft { LaeuftZeichen(spielt: spielt) }
                    Spacer(minLength: 12)
                    Text(zeitText(track.dauerS))
                        .font(Schrift.text(22).monospacedDigit())
                        .foregroundStyle(Farben.leise)
                        .frame(width: 92, alignment: .trailing)
                }
            }
            .buttonStyle(ZeilenStil())
            if let merken {
                HerzKnopf(an: gemerkt, tun: merken)
            } else if gemerkt {
                Image(systemName: "heart.fill").font(.system(size: 22)).foregroundStyle(Farben.herz)
                    .frame(width: 60)
            }
        }
    }
}

// MARK: - Favorit / Später hören (Stufe G)

/// Zwei Einträge für jedes Kontextmenü: „Favorit" (Navidrome-Stern) und
/// „Später hören" (eigene Liste). Beschriftung folgt dem aktuellen Stand.
struct MerkMenue: View {
    @EnvironmentObject var zustand: Zustand
    let art: MerkArt

    var body: some View {
        Button(zustand.istFavorit(art) ? String(localized: "No longer a favourite") : String(localized: "Favourite")) { zustand.favoritUmschalten(art) }
        Button(zustand.istSpaeter(art) ? String(localized: "Remove from Listen Later") : String(localized: "Listen Later")) { zustand.spaeterUmschalten(art) }
    }
}

// MARK: - Play/Pause der Siri-Remote

extension View {
    /// Play/Pause der Fernbedienung schaltet die Wiedergabe um (Linn, bei
    /// Quelle Roon leitet der Server an Roon weiter). Sitzt an der Wurzel und
    /// an jedem Vollbild/Sheet ohne Textfeld: Präsentationen sind eigene
    /// Ebenen, die den Befehl der Wurzel nicht erreichen. Hat ein Textfeld
    /// oder die Suchtastatur den Fokus, gehört die Taste der Tastatur.
    /// Links/Rechts/Klick bleiben Fokusnavigation.
    func wiedergabeTaste(_ zustand: Zustand) -> some View {
        onPlayPauseCommand { zustand.umschalten() }
    }
}
