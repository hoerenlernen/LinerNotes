// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Goran Ristic and contributors
//
//  Modelle.swift
//  Liner Notes für Apple TV
//
//  Die Strukturen bilden die Antworten des Servers ab. Zwei Grundsätze:
//
//  1. Fast alles ist optional. Der Server lässt Felder weg, wenn es nichts
//     zu sagen gibt – etwa bei einer Quelle ohne Bibliotheksdatei. Eine
//     App, die Werte erzwingt, würde bei Radio oder AirPlay abstürzen.
//  2. Die deutschen Feldnamen der API werden übernommen. Eine Übersetzung
//     in englische Namen wäre eine zweite Namensebene, die bei jedem
//     Vergleich mit dem Server neu durchdacht werden müsste.
//

import Foundation

// MARK: - Now Playing

/// Was der Server aus dem Repo „Hören lernen" beisteuert.
///
/// Der Laufkommentar kommt bewusst fertig berechnet vom Server: Auf dem
/// Fernseher gibt es keine zweite Quelle für die Abspielposition, und
/// eine eigene Zeitrechnung im Client würde bei jedem Sprung driften.
struct Hoerhinweis: Decodable, Equatable {
    var id: String?
    var text: String?
    var typ: String?
    var dauer: Int?
    var restS: Int?
    var anteil: Double?
    var instrumente: [String]?

    enum CodingKeys: String, CodingKey {
        case id, text, typ, dauer, anteil, instrumente
        case restS = "rest_s"
    }
}

struct Besetzungsgruppe: Decodable, Equatable {
    var name: String?
    var farbe: String?
    var instrumente: [String]?
}

struct Besetzung: Decodable, Equatable {
    var art: String?
    var gruppen: [Besetzungsgruppe]?
}

struct Hoerenlernen: Decodable, Equatable {
    var zugeordnetUeber: String?
    var quelle: String?
    var lizenz: String?
    var repo: String?
    var woraufAchten: [String]?
    var modus: String?
    var aufnahme: String?
    var besetzung: Besetzung?
    var abschnitte: [String]?
    var tracksMitHinweisen: [Int]?
    var hinweis: Hoerhinweis?
    var imTitel: Int?

    enum CodingKeys: String, CodingKey {
        case quelle, lizenz, repo, modus, aufnahme, besetzung, abschnitte, hinweis
        case zugeordnetUeber = "zugeordnet_ueber"
        case woraufAchten = "worauf_achten"
        case tracksMitHinweisen = "tracks_mit_hinweisen"
        case imTitel = "im_titel"
    }

    /// Nur anzeigen, wenn es wirklich etwas zu zeigen gibt.
    var hatInhalt: Bool {
        !(woraufAchten?.isEmpty ?? true) || hinweis != nil
            || !(besetzung?.gruppen?.isEmpty ?? true)
    }
}

struct Jetzt: Decodable {
    var laeuft: Bool?
    var folge: Int?
    var startId: String?
    var transport: String?
    var grund: String?
    var zuordnung: String?
    var quelle: Quelle?
    var zeit: Zeit?
    var bitperfekt: Bitperfekt?
    var titel: String?
    var album: String?
    var artist: String?
    var komponist: String?
    var interpret: String?
    var jahr: String?
    var genre: String?
    var tracknummer: String?
    var qualitaet: String?
    var albumId: Int?
    var coverExtern: String?
    var aktuellerPfad: String?
    var lyrics: String?
    var favorit: Bool?
    var favoriten: [String]?
    var ohneDatei: Bool?
    var ohneTitelinfos: Bool?
    var kopfHerkunft: String?
    var treffer: Treffer?
    var dr: DR?
    var fakten: [Faktum]?
    var schlagworte: [Schlagwort]?
    var mitwirkende: [Mitwirkender]?
    var eigene: [Textblock]?
    var tracks: [Track]?
    var werke: Werke?
    var nurQuelle: NurQuelle?
    /// Bei Stillstand liefert der Server das zuletzt Gehörte mit.
    var zuletzt: ZuletztGehoert?
    /// „Hören lernen" – Hinweise aus dem gleichnamigen Repo.
    var hoerenlernen: Hoerenlernen?
    /// Was gerade bedienbar ist (bei Roon von Roon, sonst vom Linn). Kommt
    /// mit jedem Zustand, damit ein Quellenwechsel die Knöpfe sofort
    /// umstellt. Ältere Server schicken es nicht – dann gilt der Steuerstand.
    var steuerung: SteuerStand?
    /// Albumkünstler des laufenden Albums (Lesemodell, Server ab Schnitt 1).
    var kuenstlerId: Int?
    var kuenstler: [KuenstlerVerweis]?

    enum CodingKeys: String, CodingKey {
        case kuenstler
        case kuenstlerId = "kuenstler_id"
        case laeuft, folge, transport, grund, zuordnung, quelle, zeit
        case bitperfekt, titel, album, artist, komponist, interpret, jahr
        case genre, tracknummer, qualitaet, lyrics, favorit, favoriten
        case treffer, dr, fakten, schlagworte, mitwirkende, eigene, tracks, werke
        case startId = "start_id"
        case albumId = "album_id"
        case coverExtern = "cover_extern"
        case aktuellerPfad = "aktueller_pfad"
        case ohneDatei = "ohne_datei"
        case ohneTitelinfos = "ohne_titelinfos"
        case kopfHerkunft = "kopf_herkunft"
        case nurQuelle = "nur_quelle"
        case zuletzt, hoerenlernen, steuerung
    }

    /// Läuft gerade wirklich etwas – oder zeigen wir nur Erinnerung?
    var spieltAb: Bool { (laeuft ?? false) && (transport?.lowercased() == "playing") }
    var pausiert: Bool { (laeuft ?? false) && (transport?.lowercased() == "paused") }
    var gestoppt: Bool { !(laeuft ?? false) }
}

/// Was der Server bei Stillstand als „zuletzt gespielt" mitgibt. Bewusst
/// eine eigene, flachere Struktur: sie wird nur zur Anzeige gebraucht.
struct ZuletztGehoert: Decodable {
    var titel: String?
    var album: String?
    var artist: String?
    var albumId: Int?
    var tracks: [Track]?
    var werke: Werke?
    var kuenstlerId: Int?

    enum CodingKeys: String, CodingKey {
        case titel, album, artist, tracks, werke
        case albumId = "album_id"
        case kuenstlerId = "kuenstler_id"
    }
}

struct Quelle: Decodable {
    var index: Int?
    var typ: String?
    var name: String?
    var format: String?
}

struct NurQuelle: Decodable {
    var name: String?
    var format: String?
}

struct Zeit: Decodable {
    var positionS: Double?
    var dauerS: Double?
    enum CodingKeys: String, CodingKey {
        case positionS = "position_s"
        case dauerS = "dauer_s"
    }
}

struct Treffer: Decodable {
    var album: Bool?
    var titel: Bool?
    var zuordnung: String?
}

struct Bitperfekt: Decodable {
    var stand: String?          // bitperfekt | abweichend | unbekannt | uebertragung
    var text: String?
    var grund: String?
}

struct DR: Decodable {
    var dr: Int?
    var exakt: Double?
    var min: Int?
    var max: Int?
    var stufe: String?          // gruen | gelb | orange | rot
    var tracks: Int?
}

struct Faktum: Decodable {
    var titel: String
    var wert: String
    var extern: Bool?
    var ausgabe: Bool?
}

struct Schlagwort: Decodable {
    var titel: String
    var wert: String
}

struct Mitwirkender: Decodable {
    var rolle: String
    var name: String
}

struct Textblock: Decodable, Identifiable {
    var feld: String
    var titel: String
    var text: String
    var textart: String?
    var auszug: Bool?
    var quelle: String?
    var quelleUrl: String?
    var zeichen: Int?
    var liste: [Besetzungseintrag]?

    var id: String { feld }

    enum CodingKeys: String, CodingKey {
        case feld, titel, text, textart, auszug, quelle, zeichen, liste
        case quelleUrl = "quelle_url"
    }
}

struct Besetzungseintrag: Decodable {
    var name: String?
    var rolle: String?
}

struct Track: Decodable, Identifiable, Hashable {
    var disc: Int?
    var nr: Int?
    var titel: String?
    var anzeige: String?
    var dauerS: Double?
    var pfad: String?
    var dr: Double?

    /// Der Pfad ist eindeutig; fehlt er, dient die Kombination als Notnagel.
    var id: String { pfad ?? "\(disc ?? 1)-\(nr ?? 0)-\(titel ?? "")" }

    var beschriftung: String { anzeige ?? titel ?? "—" }

    enum CodingKeys: String, CodingKey {
        case disc, nr, titel, anzeige, pfad, dr
        case dauerS = "dauer_s"
    }

    static func == (a: Track, b: Track) -> Bool { a.id == b.id }
    func hash(into h: inout Hasher) { h.combine(id) }
}

struct Werke: Decodable {
    var quelle: String?         // tags | titel
    var gruppen: [Werkgruppe]?
}

struct Werkgruppe: Decodable, Identifiable {
    var werk: String?
    var tracks: [Track]

    var id: String { werk ?? (tracks.first?.id ?? UUID().uuidString) }
}

// MARK: - Steuerung

struct SteuerStand: Decodable {
    var an: Bool?
    var lautstaerke: Lautstaerke?
    var kannSpringen: Bool?
    var kannPausieren: Bool?
    var kannWeiter: Bool?
    var kannZurueck: Bool?
    /// Raumname des Linn („Spielt auf …“, Mini-Steuerleiste).
    var raum: String?
    /// Server kann „Mix ab hier“ (LINER_MIX_BEFEHL gesetzt).
    var mix: Bool?
    /// false: Server läuft, aber der Player antwortet nicht.
    var erreichbar: Bool?
    var grund: String?

    enum CodingKeys: String, CodingKey {
        case an, lautstaerke, raum, mix, erreichbar, grund
        case kannSpringen = "kann_springen"
        case kannPausieren = "kann_pausieren"
        case kannWeiter = "kann_weiter"
        case kannZurueck = "kann_zurueck"
    }
}

struct Lautstaerke: Decodable {
    var wert: Int?
    var stumm: Bool?
    var grenze: Int?
    var schrittMax: Int?

    enum CodingKeys: String, CodingKey {
        case wert, stumm, grenze
        case schrittMax = "schritt_max"
    }
}

/// Einheitliche Antwort der Steuerbefehle: `{ok, grund, …}`.
struct Befehlsantwort: Decodable {
    var ok: Bool?
    var grund: String?
    var hinweis: String?
    var stand: Lautstaerke?
    var gesetzt: Bool?
    var anzahl: Int?
    var navidrome: Bool?
    var inWarteschlange: Bool?

    enum CodingKeys: String, CodingKey {
        case ok, grund, hinweis, stand, gesetzt, anzahl, navidrome
        case inWarteschlange = "in_warteschlange"
    }
}

// MARK: - Merkliste, Suche, Verlauf

struct MerklisteAntwort: Decodable {
    var anzahl: Int?
    var eintraege: [Merkeintrag]?
}

struct Merkeintrag: Decodable, Identifiable {
    var id: Int
    var pfad: String?
    var albumId: Int?
    var artist: String?
    var album: String?
    var titel: String?
    var dauerS: Double?
    var quelle: String?
    var resUrl: String?
    var dateiFehlt: Bool?
    var disc: Int?
    var nr: Int?
    var kuenstlerId: Int?
    var gesetztAm: Double?

    enum CodingKeys: String, CodingKey {
        case disc, nr
        case kuenstlerId = "kuenstler_id"
        case gesetztAm = "gesetzt_am"
        case id, pfad, artist, album, titel, quelle
        case albumId = "album_id"
        case dauerS = "dauer_s"
        case resUrl = "res_url"
        case dateiFehlt = "datei_fehlt"
    }
}

struct SucheAntwort: Decodable {
    var treffer: [Suchtreffer]?
    var gesamt: Int?
    var fehler: String?
}

struct Suchtreffer: Decodable, Identifiable {
    var album: String?
    var artist: String?
    var albumId: Int?
    var anzahl: Int?
    var titel: [Suchtitel]?
    var kuenstlerId: Int?

    var id: String { "\(album ?? "")|\(artist ?? "")" }

    enum CodingKeys: String, CodingKey {
        case kuenstlerId = "kuenstler_id"
        case album, artist, anzahl, titel
        case albumId = "album_id"
    }
}

struct Suchtitel: Decodable, Identifiable {
    var nr: Int?
    var titel: String?
    var dauerS: Double?
    var id: String { "\(nr ?? 0)-\(titel ?? "")" }
    enum CodingKeys: String, CodingKey {
        case nr, titel
        case dauerS = "dauer_s"
    }
}

struct VerlaufAntwort: Decodable {
    var eintraege: [Verlaufseintrag]?
}

struct Verlaufseintrag: Decodable, Identifiable {
    var albumId: Int?
    var artist: String?
    var album: String?
    var quelle: String?
    var zuletzt: Double?
    var anzahl: Int?
    var kuenstlerId: Int?

    var id: String { "\(albumId ?? 0)|\(album ?? "")|\(artist ?? "")" }

    enum CodingKeys: String, CodingKey {
        case kuenstlerId = "kuenstler_id"
        case artist, album, quelle, zuletzt, anzahl
        case albumId = "album_id"
    }
}

struct Versionsantwort: Decodable {
    var api: Int?
    var steuerung: Bool?
    var navidrome: Bool?
}

/// GET /api/hoerdaten – nur lesend: Quelle der Hörzahlen, Scrobbel-Ziele.
struct Hoerdaten: Decodable {
    struct Konto: Decodable, Hashable {
        var konto: String
        var wiedergaben: Int?
        var gezaehlt: Bool?
        var abgeglichen: Double?
    }
    struct Ziel: Decodable, Hashable {
        var ziel: String
        var bereit: Bool?
        var offen: Int?
        var zuletztGesendet: Double?
        var fehler: String?
        enum CodingKeys: String, CodingKey {
            case ziel, bereit, offen, fehler
            case zuletztGesendet = "zuletzt_gesendet"
        }
    }
    var quelle: String
    var konten: [Konto]?
    var quote: Double?
    var zugeordnetAm: Double?
    var scrobbelnAn: [Ziel]?
    enum CodingKeys: String, CodingKey {
        case quelle, konten, quote
        case zugeordnetAm = "zugeordnet_am"
        case scrobbelnAn = "scrobbeln_an"
    }
}

// MARK: - Katalog (Künstler- und Albumseite)

struct KuenstlerVerweis: Decodable, Hashable, Identifiable {
    var id: Int
    var name: String
    var rolle: String?
}

/// Albumkarte, wie sie Künstlerseite und Ausgaben liefern.
struct Albumkarte: Decodable, Identifiable, Hashable {
    var albumId: Int
    var album: String?
    var artist: String?
    var jahr: Int?
    var ausgabejahr: Int?
    var tracks: Int?
    var dauerS: Double?
    var bits: Int?
    var samplerate: Int?
    var genre: String?
    var typ: String?
    var werkId: Int?
    var ausgaben: Int?
    /// Musikerseite: auf wie vielen Titeln dieses Albums die Person mitwirkt.
    var titelMit: Int?

    var id: Int { albumId }

    enum CodingKeys: String, CodingKey {
        case werkId = "werk_id"
        case titelMit = "titel_mit"
        case ausgaben
        case album, artist, jahr, ausgabejahr, tracks, bits, samplerate, genre, typ
        case albumId = "album_id"
        case dauerS = "dauer_s"
    }
}

struct Werkgruppe2: Decodable, Identifiable {
    var typ: String
    var titel: String
    var alben: [Albumkarte]
    var id: String { typ }
}

struct TopSong: Decodable, Identifiable {
    var titel: String
    var albumId: Int
    var album: String?
    var disc: Int?
    var nr: Int?
    var dauerS: Double?
    var rang: Int?

    var id: String { "\(albumId)-\(disc ?? 1)-\(nr ?? 0)" }

    enum CodingKeys: String, CodingKey {
        case titel, album, disc, nr, rang
        case albumId = "album_id"
        case dauerS = "dauer_s"
    }
}

struct AehnlicherKuenstler: Decodable, Identifiable {
    var id: Int
    var name: String
    var match: Double?
}

struct KuenstlerSeite: Decodable {
    var id: Int
    var name: String
    var anzahlAlben: Int?
    var werke: [Werkgruppe2]
    var erscheintAuf: [Albumkarte]
    var alsKomponist: [Albumkarte]
    var aehnlich: [AehnlicherKuenstler]?
    var topSongs: [TopSong]?
    var spieltAuf: [Albumkarte]?

    enum CodingKeys: String, CodingKey {
        case id, name, werke, aehnlich
        case spieltAuf = "spielt_auf"
        case anzahlAlben = "anzahl_alben"
        case erscheintAuf = "erscheint_auf"
        case alsKomponist = "als_komponist"
        case topSongs = "top_songs"
    }
}

struct AlbumTrack: Decodable, Identifiable {
    var disc: Int
    var nr: Int?
    var titel: String?
    var dauerS: Double?
    var artist: String?
    var pfad: String?
    var gemerkt: Bool?
    var trackId: Int?
    var mitwirkende: TitelMitwirkende?

    var id: String { "\(disc)-\(nr ?? 0)-\(titel ?? "")" }

    enum CodingKeys: String, CodingKey {
        case disc, nr, titel, artist, pfad, gemerkt, mitwirkende
        case dauerS = "dauer_s"
        case trackId = "track_id"
    }
}

// MARK: - Mitwirkende (Stufe D)

/// Eine Person mit ihren Rollen (deutsch) auf einem Titel oder Album.
struct Person: Decodable, Identifiable, Hashable {
    var id: Int
    var name: String
    var rollen: [String]
    var gruppe: String?
    var quellen: [String]?

    /// "Gitarre, Gesang" – höchstens zwei Rollen für die Kurzanzeige.
    var rollenKurz: String { rollen.prefix(2).joined(separator: ", ") }
}

struct TitelMitwirkende: Decodable, Hashable {
    var kurz: [Person]
    var weitere: Int?
    var gesamt: Int?
}

/// GET /api/album/{id}/mitwirkende[?track_id=]
struct MitwirkendenListe: Decodable {
    struct Gruppe: Decodable, Identifiable {
        var gruppe: String
        var personen: [Person]
        var id: String { gruppe }
        var titel: String {
            switch gruppe {
            case "musik": return String(localized: "Music")
            case "komposition": return String(localized: "Composition and lyrics")
            case "produktion": return String(localized: "Production")
            case "technik": return String(localized: "Recording and engineering")
            case "gestaltung": return String(localized: "Design")
            default: return String(localized: "Other")
            }
        }
    }
    var gruppen: [Gruppe]
}

/// GET /api/musiker/{id}
struct MusikerSeite: Decodable {
    struct Partner: Decodable, Identifiable, Hashable {
        var id: Int
        var name: String
        var rolle: String?
        var gemeinsam: Int?
    }
    var id: Int
    var name: String
    var rollen: [String]
    var titel: Int
    var alben: Int
    var kuenstlerseite: Bool?
    var spieltAuf: [Albumkarte]
    var oftZusammenMit: [Partner]
    var quellen: [String]?

    enum CodingKeys: String, CodingKey {
        case id, name, rollen, titel, alben, kuenstlerseite, quellen
        case spieltAuf = "spielt_auf"
        case oftZusammenMit = "oft_zusammen_mit"
    }
}

struct AlbumDR: Decodable {
    var dr: Int?
    var drMin: Int?
    var drMax: Int?
    enum CodingKeys: String, CodingKey {
        case dr
        case drMin = "dr_min"
        case drMax = "dr_max"
    }
}

struct AlbumSeite: Decodable {
    var albumId: Int
    var album: String?
    var artist: String?
    var jahr: Int?
    var genre: String?
    var label: String?
    var bits: Int?
    var samplerate: Int?
    var dauerS: Double?
    var anzahlTracks: Int?
    var typ: String?
    var kuenstler: [KuenstlerVerweis]
    var discs: Int?
    var tracks: [AlbumTrack]
    var dr: AlbumDR?
    var ausgaben: [Albumkarte]
    var aufAllenTiteln: [Person]?

    enum CodingKeys: String, CodingKey {
        case album, artist, jahr, genre, label, bits, samplerate, typ, kuenstler
        case discs, tracks, dr, ausgaben
        case aufAllenTiteln = "auf_allen_titeln"
        case albumId = "album_id"
        case dauerS = "dauer_s"
        case anzahlTracks = "anzahl_tracks"
    }

    var albumKuenstler: [KuenstlerVerweis] { kuenstler.filter { $0.rolle == "album" } }
}

/// Antwort von /api/abspielen.
struct Abspielantwort: Decodable {
    var ok: Bool?
    var grund: String?
    var anzahl: Int?
    var eingereiht: Int?
    var hinweis: String?
}

/// Ziele innerhalb eines Reiters.
// MARK: - Gegliederte Suche (Stufe E)

struct SuchErgebnis: Decodable {
    var verfuegbar: Bool?
    var aehnlich: Bool?
    var gesamt: [String: Int]?
    var kuenstler: [SuchKuenstler]?
    var alben: [Albumkarte]?
    var titel: [SuchTitel]?
    var mitwirkende: [SuchPerson]?
    var genres: [SuchGenre]?

    var leer: Bool {
        (kuenstler ?? []).isEmpty && (alben ?? []).isEmpty && (titel ?? []).isEmpty
            && (mitwirkende ?? []).isEmpty && (genres ?? []).isEmpty
    }
    func anzahl(_ gruppe: String) -> Int { gesamt?[gruppe] ?? 0 }
}

struct SuchKuenstler: Decodable, Identifiable, Hashable {
    var id: Int
    var name: String
    var alben: Int?
    var titelMit: Int?
    enum CodingKeys: String, CodingKey {
        case id, name, alben
        case titelMit = "titel_mit"
    }
}

struct SuchPerson: Decodable, Identifiable, Hashable {
    var id: Int
    var name: String
    var rollen: [String]?
    var titel: Int?
}

struct SuchGenre: Decodable, Identifiable, Hashable {
    var genre: String
    var alben: Int?
    var id: String { genre }
}

struct SuchTitel: Decodable, Identifiable, Hashable {
    var trackId: Int
    var albumId: Int
    var disc: Int?
    var nr: Int?
    var titel: String
    var artist: String?
    var album: String?
    var dauerS: Double?
    var kuenstlerId: Int?
    var pfad: String?
    var id: Int { trackId }
    enum CodingKeys: String, CodingKey {
        case titel, artist, album, disc, nr, pfad
        case trackId = "track_id"
        case albumId = "album_id"
        case dauerS = "dauer_s"
        case kuenstlerId = "kuenstler_id"
    }
}

/// Eine Gruppe vollständig („Alle zeigen“). Treffer je nach Gruppe.
struct SuchGruppe<T: Decodable>: Decodable {
    var verfuegbar: Bool?
    var treffer: [T]?
    var gesamt: Int?
}

// MARK: - Playlisten (Stufe F, gespeichert in Navidrome)

struct PlaylistKopf: Decodable, Identifiable, Hashable {
    var id: String
    var name: String
    var kommentar: String?
    var dauerS: Double?
    var titel: Int?
    var stand: String?
    var art: String?
    var coverIds: [Int]?
    var enthaelt: Int?

    var vonJarv: Bool { art == "jarv" }
    enum CodingKeys: String, CodingKey {
        case id, name, kommentar, titel, stand, art, enthaelt
        case dauerS = "dauer_s"
        case coverIds = "cover_ids"
    }
}

struct PlaylistListe: Decodable {
    var playlisten: [PlaylistKopf]?
    var gefragt: Int?
}

struct PlaylistEintrag: Decodable, Identifiable, Hashable {
    var index: Int
    var songId: String?
    var pfad: String?
    var titel: String?
    var artist: String?
    var album: String?
    var dauerS: Double?
    var fehlt: Bool?
    var trackId: Int?
    var albumId: Int?
    var disc: Int?
    var nr: Int?
    var id: Int { index }
    enum CodingKeys: String, CodingKey {
        case index, titel, artist, album, fehlt, disc, nr, pfad
        case songId = "song_id"
        case dauerS = "dauer_s"
        case trackId = "track_id"
        case albumId = "album_id"
    }
}

struct PlaylistSeite: Decodable {
    var id: String
    var name: String
    var kommentar: String?
    var dauerS: Double?
    var titel: Int?
    var stand: String?
    var art: String?
    var coverIds: [Int]?
    var eintraege: [PlaylistEintrag]?
    enum CodingKeys: String, CodingKey {
        case id, name, kommentar, titel, stand, art, eintraege
        case dauerS = "dauer_s"
        case coverIds = "cover_ids"
    }
}

struct PlaylistAntwort: Decodable {
    var ok: Bool?
    var grund: String?
    var id: String?
    var name: String?
    var hinzugefuegt: Int?
    var schonDrin: Int?
    var fehlend: Int?
    var gesichert: String?
    enum CodingKeys: String, CodingKey {
        case ok, grund, id, name, hinzugefuegt, fehlend, gesichert
        case schonDrin = "schon_drin"
    }
}

/// Was „Zu Playlist hinzufügen…" hinzufügen soll – ein Titel (per Track-ID,
/// Stelle im Album oder Dateipfad) oder ein ganzes Album.
struct HinzuAuftrag: Identifiable {
    let id = UUID()
    var titel: String
    var unter: String?
    var trackIds: [Int] = []
    var albumId: Int? = nil
    var stelle: (albumId: Int, disc: Int, nr: Int)? = nil
    var pfad: String? = nil

    var koerper: [String: Any] {
        if !trackIds.isEmpty { return ["track_ids": trackIds] }
        if let s = stelle { return ["stellen": [["album_id": s.albumId, "disc": s.disc, "nr": s.nr]]] }
        if let p = pfad { return ["pfad": p] }
        if let a = albumId { return ["album_id": a] }
        return [:]
    }
    var abfrage: [URLQueryItem] {
        if !trackIds.isEmpty { return [URLQueryItem(name: "track_ids", value: trackIds.map(String.init).joined(separator: ","))] }
        if let s = stelle { return [URLQueryItem(name: "stelle", value: "\(s.albumId):\(s.disc):\(s.nr)")] }
        if let p = pfad { return [URLQueryItem(name: "pfad", value: p)] }
        if let a = albumId { return [URLQueryItem(name: "album_id", value: String(a))] }
        return []
    }
    /// Anzahl der Titel, wenn bekannt (Album: unbekannt -> nil)
    var anzahl: Int? { albumId != nil && trackIds.isEmpty && stelle == nil && pfad == nil ? nil : 1 }
}

enum Ziel: Hashable {
    case kuenstler(Int)
    case album(Int)
    case werk(Int)
    case genre(String)
    case jahrzehnt(Int)
    case musiker(Int)
    /// volle Liste: Titel (trackId) oder ganzes Album (nil)
    case mitwirkende(albumId: Int, trackId: Int?, titel: String)
    /// Suche: eine Gruppe vollständig
    case suchgruppe(gruppe: String, text: String)
    case playlisten
    case playlist(String)
}

// MARK: - Übersichten (Stufe C)

/// Karte der Alben-Übersicht: ein Werk (Hauptausgabe) oder eine Ausgabe.
struct Werkkarte: Decodable, Identifiable, Hashable {
    var albumId: Int
    var werkId: Int?
    var album: String?
    var artist: String?
    var kuenstlerId: Int?
    var jahr: Int?
    var genre: String?
    var typ: String?
    var ausgaben: Int?
    var dr: Int?
    var gehoert: Int?
    var gemerkt: Bool?

    var id: Int { albumId }

    enum CodingKeys: String, CodingKey {
        case album, artist, jahr, genre, typ, ausgaben, dr, gehoert, gemerkt
        case albumId = "album_id"
        case werkId = "werk_id"
        case kuenstlerId = "kuenstler_id"
    }

    /// Als Albumkarte (gemeinsame Kartenansicht).
    var alsAlbumkarte: Albumkarte {
        Albumkarte(albumId: albumId, album: album, artist: artist, jahr: jahr, ausgabejahr: nil,
                   tracks: nil, dauerS: nil, bits: nil, samplerate: nil, genre: genre, typ: typ,
                   werkId: werkId, ausgaben: ausgaben)
    }
}

struct Facette: Decodable, Hashable {
    var genre: String?
    var jahrzehnt: Int?
    var typ: String?
    var alben: Int
}

struct Facetten: Decodable {
    var genres: [Facette]
    var jahrzehnte: [Facette]
    var typen: [Facette]
}

struct AlbenAntwort: Decodable {
    var gesamt: Int
    var seite: Int
    var groesse: Int
    var buchstaben: [String: Int]?
    var eintraege: [Werkkarte]
    var facetten: Facetten?
}

struct Kachel: Decodable, Identifiable, Hashable {
    var genre: String?
    var jahrzehnt: Int?
    var alben: Int
    var coverIds: [Int]

    var id: String { genre ?? String(jahrzehnt ?? 0) }

    enum CodingKeys: String, CodingKey {
        case genre, jahrzehnt, alben
        case coverIds = "cover_ids"
    }
}

struct EntdeckenAntwort: Decodable {
    var weiterhoeren: [Werkkarte]
    var neuHinzugefuegt: [Werkkarte]?
    var genres: [Kachel]
    var jahrzehnte: [Kachel]
    var woche: Woche?
    var spaeter: MerkTeil?
    var jahrestag: Jahrestag?
    var albumDesTages: AlbumDesTages?

    enum CodingKeys: String, CodingKey {
        case weiterhoeren, genres, jahrzehnte, woche, spaeter, jahrestag
        case neuHinzugefuegt = "neu_hinzugefuegt"
        case albumDesTages = "album_des_tages"
    }
}

/// Ein Album für heute, bevorzugt nie oder lange nicht gehört.
struct AlbumDesTages: Decodable, Hashable {
    var albumId: Int
    var album: String?
    var artist: String?
    var jahr: Int?
    var genre: String?
    /// "nie" | "lange" | nil
    var grund: String?

    enum CodingKeys: String, CodingKey {
        case album, artist, jahr, genre, grund
        case albumId = "album_id"
    }
}

/// Warteschlange des Linn (GET /api/warteschlange).
struct WarteschlangeAntwort: Decodable {
    var eintraege: [WarteEintrag]
}

struct WarteEintrag: Decodable, Identifiable, Hashable {
    var id: Int
    var titel: String
    var artist: String?
    var album: String?
    var albumId: Int?
    var dauerS: Double?
    var pfad: String?
    var laeuft: Bool

    enum CodingKeys: String, CodingKey {
        case id, titel, artist, album, pfad, laeuft
        case albumId = "album_id"
        case dauerS = "dauer_s"
    }
}

/// „Heute vor 50 Jahren erschien …“ – Erstveröffentlichung laut Quelle
/// (MusicBrainz), nur Alben aus der eigenen Sammlung.
struct Jahrestag: Decodable, Hashable {
    var albumId: Int
    var album: String
    var artist: String?
    var datum: String
    var jahre: Int
    var quelle: String?

    enum CodingKeys: String, CodingKey {
        case album, artist, datum, jahre, quelle
        case albumId = "album_id"
    }
}

// MARK: - Stufe G: Deine Woche, Gemerkt, Später hören

/// „Deine Woche": Top-Künstler und -Alben nach Hördauer (7 Tage).
struct Woche: Decodable {
    struct Eintrag: Decodable, Identifiable, Hashable {
        var id: Int?
        var name: String?
        var werkId: Int?
        var albumId: Int?
        var album: String?
        var artist: String?
        var sekunden: Int
        var schluessel: String { "\(id ?? 0)-\(werkId ?? 0)" }
        enum CodingKeys: String, CodingKey {
            case id, name, album, artist, sekunden
            case werkId = "werk_id"
            case albumId = "album_id"
        }
    }
    var tage: Int?
    var sekunden: Int?
    var quelle: String?
    var kuenstler: [Eintrag]
    var alben: [Eintrag]
}

struct MerkKuenstler: Decodable, Identifiable, Hashable {
    var id: Int
    var name: String
    var coverId: Int?
    enum CodingKeys: String, CodingKey {
        case id, name
        case coverId = "cover_id"
    }
}

/// Titel aus „Später hören" (über den Dateipfad gemerkt).
struct MerkTitel: Decodable, Identifiable, Hashable {
    var pfad: String
    var titel: String?
    var albumId: Int?
    var disc: Int?
    var nr: Int?
    var dauerS: Double?
    var album: String?
    var artist: String?
    var id: String { pfad }
    enum CodingKeys: String, CodingKey {
        case pfad, titel, disc, nr, album, artist
        case albumId = "album_id"
        case dauerS = "dauer_s"
    }
}

/// Eine Liste in Gemerkt: Titel, Alben, Künstler.
struct MerkTeil: Decodable {
    var titel: [MerkTitel]?
    var alben: [Albumkarte]?
    var kuenstler: [MerkKuenstler]?
    var leer: Bool { (titel ?? []).isEmpty && (alben ?? []).isEmpty && (kuenstler ?? []).isEmpty }
}

struct FavoritenTeil: Decodable {
    var titel: [Merkeintrag]?
    var alben: [Albumkarte]?
    var kuenstler: [MerkKuenstler]?
}

struct GemerktAntwort: Decodable {
    var favoriten: FavoritenTeil?
    var spaeter: MerkTeil?
    var navidrome: Bool?
}

/// Für die Beschriftung der Kontextmenüs.
struct MerkStatus: Decodable {
    struct Favorit: Decodable { var album: [Int] = []; var kuenstler: [Int] = []; var titel: [String] = [] }
    struct Spaeter: Decodable { var titel: [String] = []; var album: [Int] = []; var kuenstler: [Int] = [] }
    var favorit = Favorit()
    var spaeter = Spaeter()
}

struct BibliothekZahlen: Decodable {
    var kuenstler: Int?
    var alben: Int?
    var werke: Int?
    var titel: Int?
    var mitwirkende: Int?
}

/// Ziel von „Favorit" / „Später hören".
enum MerkArt: Equatable {
    case titel(pfad: String)
    case album(Int)
    case kuenstler(Int)
}

struct KuenstlerZeile: Decodable, Identifiable, Hashable {
    var id: Int
    var name: String
    var werke: Int
    var coverId: Int?

    enum CodingKeys: String, CodingKey {
        case id, name, werke
        case coverId = "cover_id"
    }
}

struct KuenstlerListe: Decodable {
    var gesamt: Int
    var buchstaben: [String: Int]?
    var eintraege: [KuenstlerZeile]
}

struct Ausgabe: Decodable, Identifiable {
    var ausgabe: Int
    var haupt: Bool
    var albumIds: [Int]
    var karte: Albumkarte?

    var id: Int { ausgabe }

    enum CodingKeys: String, CodingKey {
        case ausgabe, haupt, karte
        case albumIds = "album_ids"
    }
}

struct WerkSeite: Decodable {
    var werkId: Int
    var titel: String?
    var jahr: Int?
    var hauptAlbumId: Int?
    var ausgaben: [Ausgabe]

    enum CodingKeys: String, CodingKey {
        case titel, jahr, ausgaben
        case werkId = "werk_id"
        case hauptAlbumId = "haupt_album_id"
    }
}

/// Texte eines Albums (/api/album/{id}/texte).
struct Albumtexte: Decodable {
    var albumId: Int
    var album: String?
    var artist: String?
    var eigene: [Textblock]?

    enum CodingKeys: String, CodingKey {
        case album, artist, eigene
        case albumId = "album_id"
    }
}

// MARK: - Ruhemodus (Stufe H)

/// Eine Liner-Notes-Tafel: Mitwirkende, Erscheinungsjahr/Label oder ein
/// Satz aus dem Albumtext (GET /api/ruhe?pfad=…).
struct RuheTafel: Decodable, Hashable {
    var art: String
    var kopf: String?
    var titel: String?
    var text: String?
    var herkunft: String?
}

struct RuheAntwort: Decodable {
    var trackId: Int?
    var albumId: Int?
    var tafeln: [RuheTafel]
    enum CodingKeys: String, CodingKey {
        case tafeln
        case trackId = "track_id"
        case albumId = "album_id"
    }
}

// MARK: - Laufender Titel (Es läuft neu)

struct TitelPerson: Decodable, Hashable, Identifiable {
    var id: Int
    var name: String
    var rolle: String
}

/// GET /api/titel?pfad=…: Position im Album und Mitwirkende mit IDs.
struct TitelInfo: Decodable {
    var trackId: Int?
    var albumId: Int?
    var position: Int?
    var anzahl: Int?
    var mitwirkende: [TitelPerson]
    enum CodingKeys: String, CodingKey {
        case position, anzahl, mitwirkende
        case trackId = "track_id"
        case albumId = "album_id"
    }
}
