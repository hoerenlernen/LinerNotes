// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  Zustand.swift
//  Der gemeinsame Zustand der App.
//
//  Grundsatz wie im Web: Der angezeigte Zustand kommt IMMER vom Gerät,
//  nie aus einer eigenen Annahme. Es gibt keine optimistische Anzeige –
//  wer in Kazoo drückt, sieht dasselbe Bild wie wer hier drückt. Nach
//  einem eigenen Befehl gibt es lediglich eine kurze Klicksperre, damit
//  zwei schnelle Eingaben nicht zwei Befehle auslösen.
//

import Foundation
import SwiftUI
#if canImport(UIKit)
import UIKit
#endif

@MainActor
final class Zustand: ObservableObject {

    // MARK: Veröffentlichter Zustand
    @Published var jetzt = Jetzt()
    @Published var verbunden = false
    @Published var meldung: String?
    @Published var lautstaerke: Lautstaerke?
    /// Zum laufenden Titel: Position im Album, Mitwirkende mit IDs.
    @Published private(set) var titelInfo: TitelInfo?
    private var titelInfoFuer: String?
    /// Raumname des Linn für „Spielt auf …“ (nil: Zeile entfällt).
    @Published var raum: String?
    @Published var steuerungAn = false
    @Published var kannSpringen = true
    @Published var kannWeiter = true
    @Published var kannZurueck = true
    /// „Mix ab hier“ verfügbar (Server meldet es im Steuerstand).
    @Published var mixAn = false
    /// Warum gerade nicht gesteuert werden kann (nil = Server sagt „aus“).
    /// Gesetzt, wenn der Player oder der Server nicht antwortet: dann wird
    /// nachgefragt, statt die Steuerung für immer abzuschalten.
    private var steuerProblem: String?
    private var steuerNachfrage: Task<Void, Never>?
    @Published var merkliste: [Merkeintrag] = []
    @Published var verlauf: [Verlaufseintrag] = []
    @Published var suchtreffer: [Suchtreffer] = []
    @Published var suchhinweis = ""
    @Published var suchtLaeuft = false
    /// Gegliederte Suche (Stufe E). nil = alte Suche (Server ohne Index
    /// oder LINER_SUCHE=minim), dann gelten suchtreffer/suchhinweis.
    @Published var ergebnis: SuchErgebnis?
    /// „Zu Playlist hinzufügen…": gesetzt öffnet HauptAnsicht die Auswahl.
    @Published var hinzuAuftrag: HinzuAuftrag?
    /// Gewählter Reiter (HauptAnsicht) – damit ein Wiedergabestart zu
    /// „Es läuft“ wechseln kann.
    @Published var reiter = HauptAnsicht.startReiter
    /// Zählt Wiedergabestarts; der Stapel von „Es läuft“ springt dann an den Anfang.
    @Published var gestartet = 0
    /// Sprung aus einem Kontextmenü (Zum Album, Ausgaben ansehen …): der
    /// Stapel des aktiven Reiters hängt das Ziel an. Ersetzt
    /// navigationDestination(item:) in Zeilen – das wird in Lazy-Containern
    /// ignoriert und brachte Warnungen im Dutzend.
    @Published var navigiere: Ziel?
    /// Favoriten und „Später hören" – für die Kontextmenüs.
    @Published var merkstatus = MerkStatus()
    func zeige(_ ziel: Ziel) { navigiere = ziel }

    /// Nach einem Start (Ersetzen, nicht Anhängen/Als Nächstes) „Es läuft“
    /// zeigen – außer „Nach Abspielen: Hier bleiben“ ist gewählt.
    func zeigeEsLaeuft() {
        gestartet += 1
        if UserDefaults.standard.string(forKey: Einstellungen.nachAbspielenSchluessel) != "bleiben" {
            reiter = 0
        }
    }
    /// Fortlaufend interpolierte Position – der Server meldet nicht jede Sekunde.
    @Published var position: Double = 0
    /// Abdunkeln nach langer Pause (OLED-Schutz).
    @Published var abgedunkelt = false
    /// Ruhemodus sichtbar (Stufe H) und seine Tafeln zum laufenden Titel.
    @Published private(set) var ruheAktiv = false
    @Published private(set) var ruheTafeln: [RuheTafel] = []
    private var ruheFuer: String?
    private var letzteEingabe = Date()
    /// Wunsch, zu einem bestimmten Reiter zu wechseln. Nach „Album
    /// abspielen" will man sehen, was jetzt läuft – von Hand zurück zu
    /// wechseln ist ein unnötiger Schritt.
    @Published var reiterWunsch: Int?

    // MARK: Intern
    private(set) var client: ApiClient
    private var strom: EreignisStrom
    private var letzteFolge = -1
    private var startId: String?
    private var sperreBis = Date.distantPast
    private var uhr: Timer?
    private var standRef: (position: Double, zeit: Date)?
    private var pausiertSeit: Date?
    private var meldungsAufgabe: Task<Void, Never>?
    private var sucheAufgabe: Task<Void, Never>?

    var basis: URL {
        didSet {
            Einstellungen.serverAdresse = basis.absoluteString
            Task { await client.basisSetzen(basis) }
            strom.basisSetzen(basis)
            Task { await allesLaden() }
        }
    }

    init() {
        let url = URL(string: Einstellungen.serverAdresse) ?? Einstellungen.standardAdresse
        basis = url
        client = ApiClient(basis: url)
        strom = EreignisStrom(basis: url)

        strom.beiMeldung = { [weak self] stand in self?.uebernehmen(stand) }
        strom.beiVerbindung = { [weak self] an in
            guard let self else { return }
            let vorherGetrennt = !self.verbunden
            self.verbunden = an
            // Nach einer Wiederverbindung den Zustand frisch holen: der
            // Strom meldet nur Änderungen, nicht den Ist-Zustand.
            if an && vorherGetrennt { Task { await self.allesLaden() } }
        }
    }

    func starten() {
        strom.starten()
        Task { await allesLaden() }
        uhrStarten()
    }

    func beenden() {
        strom.stoppen()
        uhr?.invalidate()
        uhr = nil
        bildschirmFreigeben()
    }

    // MARK: - Zustandsübernahme

    /// Übernimmt eine Meldung des Servers – mit Schutz gegen überholte
    /// Antworten und gegen eingefrorene Anzeige nach einem Serverneustart.
    private func uebernehmen(_ stand: Jetzt) {
        if let neueId = stand.startId {
            if let alte = startId, alte != neueId {
                // Der Dienst hat neu gestartet: die Folgenummern beginnen
                // wieder bei eins. Ohne Rücksetzen würde ab hier jede
                // Meldung als „veraltet" verworfen.
                letzteFolge = -1
            }
            startId = neueId
        }
        if let folge = stand.folge {
            if folge < letzteFolge { return }
            letzteFolge = folge
        }

        jetzt = stand
        if let s = stand.steuerung {
            kannSpringen = s.kannSpringen ?? true
            kannWeiter = s.kannWeiter ?? true
            kannZurueck = s.kannZurueck ?? true
        }
        // Sicherung gegen einen hängenden Zwischenzustand: Meldet der
        // Server „gestoppt" ganz ohne Titel und ohne „zuletzt", ist das
        // meist der Moment zwischen Leeren und Füllen der Warteschlange.
        // Nach kurzer Zeit einmal nachsehen, statt auf das nächste
        // Ereignis zu warten.
        if stand.gestoppt && stand.titel == nil && stand.zuletzt == nil {
            Task { [weak self] in
                try? await Task.sleep(nanoseconds: 1_500_000_000)
                await self?.jetztLaden()
            }
        }
        let z = stand.zeit
        standRef = (z?.positionS ?? 0, Date())
        position = z?.positionS ?? 0
        bildschirmPflegen(stand)
        titelInfoLaden()
    }

    /// Einmal je Titel; ohne Index-Treffer bleibt sie leer.
    private func titelInfoLaden() {
        let pfad = jetzt.aktuellerPfad ?? ""
        guard pfad != titelInfoFuer else { return }
        titelInfoFuer = pfad
        guard !pfad.isEmpty else { titelInfo = nil; return }
        Task { [weak self] in
            guard let self else { return }
            let t = try? await self.client.hole("api/titel", TitelInfo.self,
                                                abfrage: [URLQueryItem(name: "pfad", value: pfad)])
            guard self.titelInfoFuer == pfad else { return }
            self.titelInfo = t
        }
    }

    func allesLaden() async {
        async let a: Void = jetztLaden()
        async let b: Void = steuerstandLaden()
        async let c: Void = merklisteLaden()
        async let d: Void = verlaufLaden()
        async let e: Void = merkstatusLaden()
        _ = await (a, b, c, d, e)
    }

    func jetztLaden() async {
        do {
            let stand = try await client.hole("api/now", Jetzt.self)
            uebernehmen(stand)
        } catch {
            // Kein Grund für eine Meldung: der Strom versucht es weiter.
        }
    }

    func steuerstandLaden() async {
        do {
            let s = try await client.hole("api/steuerung/stand", SteuerStand.self)
            mixAn = s.mix ?? false
            if s.an == true && s.erreichbar == false {
                steuerungAn = false
                steuerProblem = s.grund ?? String(localized: "The player is not reachable – retrying.")
                steuerstandNachfragen()
                return
            }
            steuerungAn = s.an ?? false
            steuerProblem = nil
            lautstaerke = s.lautstaerke
            if let r = s.raum, !r.isEmpty { raum = r }
            kannSpringen = s.kannSpringen ?? true
            kannWeiter = s.kannWeiter ?? true
            kannZurueck = s.kannZurueck ?? true
        } catch {
            steuerungAn = false
            steuerProblem = String(localized: "No connection to the server – retrying")
            steuerstandNachfragen()
        }
    }

    /// Nach einem Ausfall alle 15 s erneut fragen, bis es wieder geht.
    private func steuerstandNachfragen() {
        guard steuerNachfrage == nil else { return }
        steuerNachfrage = Task { [weak self] in
            try? await Task.sleep(nanoseconds: 15_000_000_000)
            guard let self else { return }
            self.steuerNachfrage = nil
            await self.steuerstandLaden()
        }
    }

    /// Meldung, wenn ein Befehl wegen fehlender Steuerung nicht rausgeht.
    private func steuerungFehlt() {
        zeige(steuerProblem ?? String(localized: "Control is switched off."))
        if steuerProblem != nil { Task { await steuerstandLaden() } }
    }

    func merklisteLaden() async {
        let antwort = try? await client.hole("api/favoriten", MerklisteAntwort.self)
        merkliste = antwort?.eintraege ?? []
    }

    func verlaufLaden() async {
        let antwort = try? await client.hole("api/verlauf", VerlaufAntwort.self)
        verlauf = antwort?.eintraege ?? []
    }

    // MARK: - Befehle

    /// Eine kurze Sperre gegen Doppeleingaben. Keine Zustandssperre – die
    /// Anzeige folgt weiterhin sofort dem Gerät.
    private func gesperrt() -> Bool {
        if Date() < sperreBis { return true }
        sperreBis = Date().addingTimeInterval(0.45)
        return false
    }

    func befehl(_ pfad: String, koerper: [String: Any]? = nil) {
        guard steuerungAn else { steuerungFehlt(); return }
        guard !gesperrt() else { return }
        Task {
            do {
                let antwort = try await client.sende(pfad, koerper: koerper)
                if antwort.ok == false { zeige(antwort.grund ?? String(localized: "Not carried out.")) }
                if let hinweis = antwort.hinweis { zeige(hinweis) }
                if let stand = antwort.stand { lautstaerke = stand }
            } catch let f as ApiFehler {
                zeige(f.errorDescription ?? String(localized: "Command did not arrive."))
            } catch {
                zeige(String(localized: "Command did not arrive."))
            }
        }
    }

    func umschalten()  { befehl("api/steuerung/umschalten") }
    /// Ähnliche Titel hinter den laufenden legen. Der Server antwortet
    /// sofort („Mix wird erstellt …“), das Ergebnis kommt als Meldung.
    func mixStarten()  { befehl("api/mix") }
    func stoppen()     { befehl("api/steuerung/stop") }
    // Die Knöpfe bleiben anwählbar, auch wenn die Quelle keinen
    // Titelwechsel erlaubt (Analogeingang, Radio, Roon ohne Verbindung).
    // Ein gesperrter Knopf wäre auf tvOS gar nicht erreichbar, und man
    // wüsste nicht, warum nichts passiert. Bei Roon schickt der Server die
    // Befehle selbst an Roon.
    func weiter() {
        guard kannWeiter else { zeige(String(localized: "This source does not allow changing tracks.")); return }
        befehl("api/steuerung/weiter")
    }
    func zurueck() {
        guard kannZurueck else { zeige(String(localized: "This source does not allow changing tracks.")); return }
        befehl("api/steuerung/zurueck")
    }

    func springen(zu sekunde: Double) {
        guard kannSpringen else { zeige(String(localized: "This source does not allow seeking.")); return }
        befehl("api/steuerung/springen", koerper: ["sekunde": Int(max(0, sekunde))])
    }

    /// Lautstärke. Die Grenzen setzt der Server; hier wird nur ein Schritt
    /// angefordert, nie ein absoluter Sprung.
    func lauter()  { befehl("api/steuerung/lautstaerke/lauter",  koerper: ["schritt": 1]) }
    func leiser()  { befehl("api/steuerung/lautstaerke/leiser",  koerper: ["schritt": 1]) }
    func stumm()   { befehl("api/steuerung/lautstaerke/stumm") }

    /// Warteschlange des Linn; nil, wenn nicht lesbar.
    func warteschlangeLaden() async -> [WarteEintrag]? {
        guard steuerungAn else { return nil }
        return try? await client.hole("api/warteschlange", WarteschlangeAntwort.self).eintraege
    }

    /// Springt zu einem Eintrag der Warteschlange (per Id, eindeutig).
    func zuEintrag(_ e: WarteEintrag) {
        guard steuerungAn else { steuerungFehlt(); return }
        guard !gesperrt() else { return }
        Task {
            do {
                _ = try await client.sende("api/steuerung/zu-titel", koerper: ["id": e.id])
            } catch let f as ApiFehler {
                zeige(f.errorDescription ?? String(localized: "Seeking not possible."))
            } catch {
                zeige(String(localized: "Seeking not possible."))
            }
        }
    }

    func zuTitel(_ track: Track) {
        guard let pfad = track.pfad else { return }
        guard steuerungAn, !gesperrt() else { return }
        Task {
            do {
                _ = try await client.sende("api/steuerung/zu-titel", koerper: ["pfad": pfad])
            } catch let f as ApiFehler {
                zeige(f.errorDescription ?? String(localized: "Seeking not possible."))
            } catch {
                zeige(String(localized: "Seeking not possible."))
            }
        }
    }

    // MARK: - Merkliste

    var laufenderGemerkt: Bool { jetzt.favorit ?? false }

    func merkenUmschalten(pfad: String? = nil) {
        guard !gesperrt() else { return }
        Task {
            do {
                var koerper: [String: Any] = [:]
                if let pfad { koerper["pfad"] = pfad }
                let antwort = try await client.sende("api/favorit", koerper: koerper)
                if antwort.ok == false {
                    zeige(antwort.grund ?? String(localized: "Not saved."))
                } else {
                    await merklisteLaden()
                    await jetztLaden()
                    await merkstatusLaden()
                }
            } catch {
                zeige(String(localized: "Not saved."))
            }
        }
    }

    func merklisteAbspielen(zufaellig: Bool = false) {
        guard steuerungAn else { return }
        Task {
            do {
                let antwort = try await client.sende("api/favoriten/abspielen",
                                                     koerper: ["ersetzen": true, "zufaellig": zufaellig])
                if antwort.ok == false { zeige(antwort.grund ?? String(localized: "Not queued.")) }
                else { zeige(String(localized: "\(antwort.anzahl ?? 0) tracks queued")); zeigeEsLaeuft() }
            } catch let f as ApiFehler {
                zeige(f.errorDescription ?? String(localized: "Not queued."))
            } catch {
                zeige(String(localized: "Not queued."))
            }
        }
    }

    // MARK: - Suche

    func suchen(_ text: String) {
        sucheAufgabe?.cancel()
        let sauber = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard sauber.count >= 2 else {
            suchtreffer = []; suchhinweis = ""; suchtLaeuft = false; ergebnis = nil
            return
        }
        suchtLaeuft = true
        sucheAufgabe = Task {
            // Kurz warten: auf der Bildschirmtastatur und beim Diktat entsteht
            // der Text stückweise; jede neue Eingabe bricht die alte Anfrage ab.
            try? await Task.sleep(nanoseconds: 250_000_000)
            guard !Task.isCancelled else { return }
            do {
                let e = try await client.hole(
                    "api/suche", SuchErgebnis.self,
                    abfrage: [URLQueryItem(name: "q", value: sauber),
                              URLQueryItem(name: "je", value: "8")])
                guard !Task.isCancelled else { return }
                if e.verfuegbar == true {
                    ergebnis = e
                    suchtreffer = []
                    suchhinweis = e.leer ? String(localized: "Nothing found.") :
                        (e.aehnlich == true ? String(localized: "No exact matches – similar spellings:") : "")
                    suchtLaeuft = false
                    return
                }
            } catch {
                guard !Task.isCancelled else { return }
                // ältere Server kennen /api/suche nicht: alter Weg
            }
            ergebnis = nil
            await alteSuche(sauber)
            suchtLaeuft = false
        }
    }

    /// Eine Gruppe vollständig („Alle zeigen“).
    func suchgruppe<T: Decodable>(_ gruppe: String, _ text: String, _ typ: T.Type) async -> [T] {
        let g = try? await client.hole(
            "api/suche/\(gruppe)", SuchGruppe<T>.self,
            abfrage: [URLQueryItem(name: "q", value: text), URLQueryItem(name: "anzahl", value: "200")])
        return g?.treffer ?? []
    }

    /// MinimServer-Suche (vor Stufe E): Titel nach Album gruppiert.
    private func alteSuche(_ sauber: String) async {
        do {
            let antwort = try await client.hole(
                "api/bibliothek/suche", SucheAntwort.self,
                abfrage: [URLQueryItem(name: "q", value: sauber),
                          URLQueryItem(name: "grenze", value: "12")])
            guard !Task.isCancelled else { return }
            suchtreffer = antwort.treffer ?? []
            if let fehler = antwort.fehler {
                suchhinweis = String(localized: "Search not possible: \(fehler)")
            } else if suchtreffer.isEmpty {
                suchhinweis = String(localized: "Nothing found.")
            } else {
                suchhinweis = String(localized: "\(suchtreffer.count) albums · \(antwort.gesamt ?? 0) tracks")
            }
        } catch {
            guard !Task.isCancelled else { return }
            suchtreffer = []
            suchhinweis = String(localized: "Search not possible.")
        }
    }

    func abspielen(album: String?, artist: String?, titel: String? = nil,
                   ersetzen: Bool = true) {
        guard steuerungAn else { return }
        Task {
            var koerper: [String: Any] = ["modus": ersetzen ? "ersetzen" : "anhaengen"]
            if let album { koerper["album"] = album }
            if let artist { koerper["artist"] = artist }
            if let titel { koerper["titel"] = titel }
            do {
                let antwort = try await client.sende("api/bibliothek/abspielen",
                                                     koerper: koerper)
                if antwort.ok == false { zeige(antwort.grund ?? String(localized: "Not queued.")) }
                else {
                    // Neuer Start: „Es läuft“ zeigen (User 30.11., ersetzt F12);
                    // Anhängen bleibt auf der Seite.
                    zeige(ersetzen ? String(localized: "Playing album") : String(localized: "Added to queue"))
                    if ersetzen { zeigeEsLaeuft() }
                    await verlaufLaden()
                    if ersetzen { await nachfassen() }
                }
            } catch let f as ApiFehler {
                zeige(f.errorDescription ?? String(localized: "Not queued."))
            } catch {
                zeige(String(localized: "Not queued."))
            }
        }
    }

    // MARK: - Abspielen per ID (Katalog)

    enum Modus: String { case ersetzen, anhaengen, alsNaechstes = "als_naechstes" }

    /// Album (ganz oder ab einem Titel) oder ein einzelner Titel. Die App
    /// schickt nur IDs; aufgelöst wird beim Server.
    func spielen(albumId: Int, disc: Int? = nil, nr: Int? = nil,
                 einzeln: Bool = false, modus: Modus = .ersetzen) {
        var koerper: [String: Any] = ["album_id": albumId, "modus": modus.rawValue]
        if let nr {
            var ab: [String: Any] = ["nr": nr]
            if let disc { ab["disc"] = disc }
            koerper["ab"] = ab
            if einzeln { koerper["einzeln"] = true }
        }
        abspielBefehl(koerper, modus: modus, einzeln: einzeln)
    }

    /// Werk: spielt immer die Hauptausgabe.
    func spielen(werkId: Int, modus: Modus = .ersetzen) {
        abspielBefehl(["werk_id": werkId, "modus": modus.rawValue], modus: modus, einzeln: false)
    }

    func spielen(musikerId: Int, modus: Modus = .ersetzen) {
        abspielBefehl(["musiker_id": musikerId, "modus": modus.rawValue], modus: modus, einzeln: false)
    }

    func kuenstlerAlles(_ id: Int) {
        abspielBefehl(["kuenstler_id": id, "art": "alles", "modus": "ersetzen"],
                      modus: .ersetzen, einzeln: false)
    }

    private func abspielBefehl(_ koerper: [String: Any], modus: Modus, einzeln: Bool) {
        guard steuerungAn else { steuerungFehlt(); return }
        guard !gesperrt() else { return }
        Task {
            do {
                let a = try await client.sende("api/abspielen", koerper: koerper)
                if a.ok == false { zeige(a.grund ?? String(localized: "Not queued.")); return }
                let was = einzeln ? String(localized: "Track") : String(localized: "\(a.anzahl ?? 0) tracks")
                switch modus {
                case .ersetzen:     zeige(einzeln ? String(localized: "Playing") : String(localized: "Playing \(was)")); zeigeEsLaeuft()
                case .anhaengen:    zeige(String(localized: "\(was) added to queue"))
                case .alsNaechstes: zeige(String(localized: "\(was) playing next"))
                }
                if let h = a.hinweis { zeige(h) }
                await verlaufLaden()
                if modus == .ersetzen { await nachfassen() }
            } catch let f as ApiFehler {
                zeige(f.errorDescription ?? String(localized: "Not queued."))
            } catch {
                zeige(String(localized: "Not queued."))
            }
        }
    }

    // MARK: - Seiten laden

    func kuenstlerLaden(_ id: Int) async -> KuenstlerSeite? {
        try? await client.hole("api/kuenstler/\(id)", KuenstlerSeite.self)
    }

    /// Startwert für „Zufällig" – fest je App-Start, damit das Blättern stabil bleibt.
    let zufallsStart = Int.random(in: 1...999_999)

    func albenLaden(sort: String, richtung: String, filter: [URLQueryItem], seite: Int,
                    groesse: Int = 200) async -> AlbenAntwort? {
        var abfrage = [URLQueryItem(name: "sort", value: sort),
                       URLQueryItem(name: "richtung", value: richtung),
                       URLQueryItem(name: "seite", value: String(seite)),
                       URLQueryItem(name: "groesse", value: String(groesse)),
                       URLQueryItem(name: "startwert", value: String(zufallsStart))]
        abfrage += filter
        return try? await client.hole("api/alben", AlbenAntwort.self, abfrage: abfrage)
    }

    // MARK: - Favorit und Später hören (Stufe G)

    func merkstatusLaden() async {
        if let s = try? await client.hole("api/merkstatus", MerkStatus.self) { merkstatus = s }
    }

    func gemerktLaden() async -> GemerktAntwort? {
        try? await client.hole("api/gemerkt", GemerktAntwort.self)
    }

    func zahlenLaden() async -> BibliothekZahlen? {
        try? await client.hole("api/bibliothek/zahlen", BibliothekZahlen.self)
    }

    /// Pfade kommen je nach Quelle absolut oder relativ zur Bibliothek.
    private func gleicherPfad(_ a: String, _ b: String) -> Bool {
        a == b || a.hasSuffix("/" + b) || b.hasSuffix("/" + a)
    }

    func istFavorit(_ art: MerkArt) -> Bool {
        switch art {
        case .titel(let p):     return merkstatus.favorit.titel.contains { gleicherPfad($0, p) }
        case .album(let a):     return merkstatus.favorit.album.contains(a)
        case .kuenstler(let k): return merkstatus.favorit.kuenstler.contains(k)
        }
    }

    func istSpaeter(_ art: MerkArt) -> Bool {
        switch art {
        case .titel(let p):     return merkstatus.spaeter.titel.contains { gleicherPfad($0, p) }
        case .album(let a):     return merkstatus.spaeter.album.contains(a)
        case .kuenstler(let k): return merkstatus.spaeter.kuenstler.contains(k)
        }
    }

    func favoritUmschalten(_ art: MerkArt) {
        let an = !istFavorit(art)
        Task {
            switch art {
            case .titel(let p):
                merkenUmschalten(pfad: p)
            case .album(let a):
                await merkBefehl("api/stern", ["art": "album", "id": a, "an": an])
            case .kuenstler(let k):
                await merkBefehl("api/stern", ["art": "kuenstler", "id": k, "an": an])
            }
            zeige(an ? String(localized: "Marked as favourite") : String(localized: "No longer a favourite"))
            try? await Task.sleep(nanoseconds: 300_000_000)
            await merkstatusLaden()
        }
    }

    func spaeterUmschalten(_ art: MerkArt) {
        let an = !istSpaeter(art)
        var k: [String: Any] = ["an": an]
        switch art {
        case .titel(let p):     k["art"] = "titel"; k["pfad"] = p
        case .album(let a):     k["art"] = "album"; k["id"] = a
        case .kuenstler(let x): k["art"] = "kuenstler"; k["id"] = x
        }
        Task {
            await merkBefehl("api/spaeter", k)
            zeige(an ? String(localized: "Saved for later") : String(localized: "Removed from Listen Later"))
            await merkstatusLaden()
        }
    }

    private func merkBefehl(_ pfad: String, _ koerper: [String: Any]) async {
        do {
            _ = try await client.sende(pfad, koerper: koerper)
        } catch let f as ApiFehler {
            zeige(f.errorDescription ?? String(localized: "Not saved."))
        } catch {
            zeige(String(localized: "Not saved."))
        }
    }

    // MARK: - Playlisten (Stufe F)

    func playlistenLaden(fuer auftrag: HinzuAuftrag? = nil) async -> [PlaylistKopf]? {
        let a = try? await client.hole("api/playlisten", PlaylistListe.self, abfrage: auftrag?.abfrage ?? [])
        return a?.playlisten
    }

    func playlistLaden(_ id: String) async -> PlaylistSeite? {
        try? await client.hole("api/playlist/\(id)", PlaylistSeite.self)
    }

    /// Schreibender Aufruf; Fehler (z. B. 409 „inzwischen geändert") als Meldung.
    @discardableResult
    func playlistBefehl(_ pfad: String, _ koerper: [String: Any]) async -> PlaylistAntwort? {
        do {
            return try await client.sende(pfad, koerper: koerper, als: PlaylistAntwort.self)
        } catch let f as ApiFehler {
            zeige(f.errorDescription ?? String(localized: "Playlist not changed."))
        } catch {
            zeige(String(localized: "Playlist not changed."))
        }
        return nil
    }

    func zuPlaylist(_ auftrag: HinzuAuftrag) { hinzuAuftrag = auftrag }

    func hinzufuegen(_ auftrag: HinzuAuftrag, zu p: PlaylistKopf) async -> Bool {
        var k = auftrag.koerper
        k["stand"] = p.stand
        guard let a = await playlistBefehl("api/playlist/\(p.id)/titel", k) else { return false }
        let n = a.hinzugefuegt ?? 0
        if n == 0 && (a.schonDrin ?? 0) > 0 {
            zeige(String(localized: "Already in “\(p.name)”"))
        } else {
            var t = n == 1 ? String(localized: "Added to “\(p.name)”") : String(localized: "\(n) tracks added to “\(p.name)”")
            if let f = a.fehlend, f > 0 { t += String(localized: " · \(f) not yet in Navidrome") }
            zeige(t)
        }
        return true
    }

    func neuePlaylist(_ name: String, mit auftrag: HinzuAuftrag?) async -> PlaylistAntwort? {
        var k = auftrag?.koerper ?? [:]
        k["name"] = name
        guard let a = await playlistBefehl("api/playlist", k) else { return nil }
        zeige(String(localized: "Playlist “\(a.name ?? name)” created"))
        return a
    }

    func spielen(playlistId: String, ab: Int = 0, einzeln: Bool = false, zufaellig: Bool = false,
                 modus: Modus = .ersetzen) {
        var k: [String: Any] = ["playlist_id": playlistId, "modus": modus.rawValue]
        if ab > 0 || einzeln { k["ab"] = ab }
        if einzeln { k["einzeln"] = true }
        if zufaellig { k["zufaellig"] = true }
        abspielBefehl(k, modus: modus, einzeln: einzeln)
    }

    func entdeckenLaden() async -> EntdeckenAntwort? {
        try? await client.hole("api/entdecken", EntdeckenAntwort.self)
    }

    /// Jahrzehnte (optional innerhalb eines Genres) – Genre als Abfrage-
    /// parameter, damit Namen mit „/" oder „&" sauber ankommen.
    func jahrzehnteLaden(genre: String?) async -> [Kachel] {
        struct A: Decodable { var jahrzehnte: [Kachel] }
        var abfrage: [URLQueryItem] = []
        if let genre { abfrage.append(URLQueryItem(name: "genre", value: genre)) }
        return (try? await client.hole("api/jahrzehnte", A.self, abfrage: abfrage))?.jahrzehnte ?? []
    }

    func kuenstlerListeLaden(seite: Int) async -> KuenstlerListe? {
        try? await client.hole("api/kuenstler", KuenstlerListe.self,
                               abfrage: [URLQueryItem(name: "seite", value: String(seite)),
                                         URLQueryItem(name: "groesse", value: "200")])
    }

    func musikerLaden(_ id: Int) async -> MusikerSeite? {
        try? await client.hole("api/musiker/\(id)", MusikerSeite.self)
    }

    func mitwirkendeLaden(albumId: Int, trackId: Int?) async -> MitwirkendenListe? {
        try? await client.hole("api/album/\(albumId)/mitwirkende", MitwirkendenListe.self,
                               abfrage: trackId.map { [URLQueryItem(name: "track_id", value: String($0))] } ?? [])
    }

    func werkLaden(_ id: Int) async -> WerkSeite? {
        try? await client.hole("api/werk/\(id)", WerkSeite.self)
    }

    func albumtexteLaden(_ id: Int) async -> Albumtexte? {
        try? await client.hole("api/album/\(id)/texte", Albumtexte.self)
    }

    func albumLaden(_ id: Int) async -> AlbumSeite? {
        try? await client.hole("api/album/\(id)", AlbumSeite.self)
    }

    func cover(_ albumId: Int?, groesse: Int? = nil) -> URL? {
        guard let albumId else { return nil }
        var s = "\(basis.absoluteString)/api/cover/\(albumId)"
        if let groesse { s += "?groesse=\(groesse)" }
        return URL(string: s)
    }

    /// Holt den Zustand nach, bis wirklich etwas läuft.
    ///
    /// Beim Einreihen leert der Server zuerst die Warteschlange. Dabei
    /// entsteht ein kurzer Zwischenzustand „gestoppt ohne Titel" – und
    /// genau darauf blieb die Anzeige hängen, weil ein früherer Versuch
    /// schon abbrach, sobald sich der Titel geändert hatte. Ein Wechsel
    /// auf „kein Titel" ist aber auch eine Änderung.
    ///
    /// Darum ist die Bedingung jetzt: warten, bis der Player spielt.
    /// Kommt es nicht dazu, hört das Nachfassen nach rund sieben Sekunden
    /// auf – der Ereignisstrom meldet es ohnehin, sobald es soweit ist.
    private func nachfassen() async {
        for warten in [0.4, 0.8, 1.2, 1.8, 2.5] {
            try? await Task.sleep(nanoseconds: UInt64(warten * 1_000_000_000))
            await jetztLaden()
            if jetzt.spieltAb { return }
        }
    }

    // MARK: - Meldungen

    func zeige(_ text: String, dauer: TimeInterval = 5) {
        meldung = text
        meldungsAufgabe?.cancel()
        meldungsAufgabe = Task {
            try? await Task.sleep(nanoseconds: UInt64(dauer * 1_000_000_000))
            guard !Task.isCancelled else { return }
            meldung = nil
        }
    }

    // MARK: - Uhr, Bildschirm und Ruhemodus

    /// Zwischen den Meldungen wird interpoliert, statt den Server zu fragen.
    /// Dieselbe Uhr prüft Pause und Ruhemodus – beides läuft weiter, ohne
    /// dass der Server etwas meldet.
    private func uhrStarten() {
        uhr?.invalidate()
        uhr = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                self.pausenpruefung()
                self.ruhepruefung()
                guard let ref = self.standRef, self.jetzt.spieltAb else { return }
                var p = ref.position + Date().timeIntervalSince(ref.zeit)
                if let dauer = self.jetzt.zeit?.dauerS, dauer > 0 { p = Swift.min(p, dauer) }
                self.position = p
            }
        }
    }

    /// Bildschirmschoner: Ist der Ruhemodus eingeschaltet, hält die App den
    /// Bildschirm, solange Musik läuft (sonst käme der tvOS-Schoner vor dem
    /// Ruhemodus) und solange der Ruhemodus sichtbar ist – er schützt selbst
    /// gegen Einbrennen (Wandern, Abdunkeln). Ist er aus, bleibt der
    /// Schoner von tvOS zuständig. Bei Pause nach der eingestellten Zeit
    /// abdunkeln, bei Stopp alles freigeben.
    private func bildschirmPflegen(_ stand: Jetzt) {
        if stand.spieltAb {
            pausiertSeit = nil
            abgedunkelt = false
        } else if stand.pausiert {
            if pausiertSeit == nil { pausiertSeit = Date() }
            pausenpruefung()
        } else {
            pausiertSeit = nil
            abgedunkelt = false
            ruheBeenden()
        }
        bildschirmAbgleichen()
        if ruheAktiv { ruheTafelnLaden() }
    }

    private func bildschirmAbgleichen() {
        let ruheAn = Einstellungen.ruheModus != "aus"
        bildschirmHalten(ruheAktiv || (ruheAn && jetzt.spieltAb))
    }

    private func bildschirmHalten(_ an: Bool) {
        #if canImport(UIKit)
        if UIApplication.shared.isIdleTimerDisabled != an {
            UIApplication.shared.isIdleTimerDisabled = an
        }
        #endif
    }

    private func bildschirmFreigeben() {
        #if canImport(UIKit)
        UIApplication.shared.isIdleTimerDisabled = false
        #endif
    }

    func pausenpruefung() {
        guard let seit = pausiertSeit else { return }
        if Date().timeIntervalSince(seit) > Double(Einstellungen.pauseDunkelMinuten * 60), !abgedunkelt {
            abgedunkelt = true
        }
    }

    // MARK: Ruhemodus (Stufe H)

    /// Jede Eingabe der Fernbedienung (Taste oder Touch-Fläche). Kommt vom
    /// Eingabewächter am Fenster; beendet einen laufenden Ruhemodus.
    func eingabe() {
        letzteEingabe = Date()
        if abgedunkelt && !ruheAktiv { abgedunkelt = false; pausiertSeit = pausiertSeit.map { _ in Date() } }
        ruheBeenden()
    }

    private func ruhepruefung() {
        guard !ruheAktiv, Einstellungen.ruheModus != "aus", jetzt.spieltAb else { return }
        if Date().timeIntervalSince(letzteEingabe) >= Double(Einstellungen.ruheNachMinuten * 60) {
            ruheStarten()
        }
    }

    func ruheStarten() {
        guard !ruheAktiv else { return }
        ruheAktiv = true
        ruheTafelnLaden()
        bildschirmAbgleichen()
    }

    func ruheBeenden() {
        guard ruheAktiv else { return }
        ruheAktiv = false
        bildschirmAbgleichen()
    }

    /// Tafeln zum laufenden Titel, einmal je Titel. Nur im Modus „Cover mit
    /// Liner Notes"; ohne Daten bleibt die Liste leer (nur Cover).
    private func ruheTafelnLaden() {
        guard Einstellungen.ruheModus == "notes" else { ruheTafeln = []; ruheFuer = nil; return }
        guard let pfad = jetzt.aktuellerPfad, !pfad.isEmpty else { ruheTafeln = []; ruheFuer = nil; return }
        guard pfad != ruheFuer else { return }
        ruheFuer = pfad
        Task { [weak self] in
            guard let self else { return }
            let a = try? await self.client.hole("api/ruhe", RuheAntwort.self,
                                                abfrage: [URLQueryItem(name: "pfad", value: pfad)])
            guard self.ruheFuer == pfad else { return }
            self.ruheTafeln = a?.tafeln ?? []
        }
    }
}
