"""The open datasets the loader reads, and the shape each file must have.

Every file is located by its CKAN resource id on donnees.montreal.ca, so the loader follows the
portal when a download URL changes. Column lists are the exact headers seen in the files; a
changed header fails validation instead of loading shifted data.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

CKAN_API = "https://donnees.montreal.ca/api/3/action"


class Kind(StrEnum):
    CSV = "csv"
    GEOJSON = "geojson"


class Col(StrEnum):
    """How a source column is typed on its way into staging."""

    TEXT = "text"
    INT = "int"
    FLOAT = "float"
    DATE = "date"  # ISO yyyy-mm-dd
    TIME = "time"  # hh:mm:ss, kept as text: "24:00:00" occurs, Postgres accepts it, Polars doesn't
    FLAG = "flag"  # "1"/"0", "True"/"False"; empty means NULL


@dataclass(frozen=True, slots=True)
class Column:
    source: str
    target: str
    type: Col
    required: bool = False  # NULL (empty) values fail validation


@dataclass(frozen=True, slots=True)
class Source:
    key: str  # also the staging table name
    package: str  # CKAN dataset (package) name
    resource_id: str
    path: str  # relative to the raw data folder
    kind: Kind
    columns: tuple[Column, ...]
    min_rows: int  # sanity floor: a truncated download fails instead of replacing good data
    unique: tuple[str, ...] = ()  # target column(s) that must be unique together
    lon_lat: tuple[str, str] | None = None  # target columns checked against the Montréal bbox
    attribution: str = "Ville de Montréal"


def c(source: str, target: str, type_: Col = Col.TEXT, *, required: bool = False) -> Column:
    return Column(source, target, type_, required)


SIGNS_PKG = "stationnement-sur-rue-signalisation-courant"
POLES_PKG = "poteaux-signalisation"
ROAD_SIGNS_PKG = "panneaux-de-signalisation"
GEOBASE_PKG = "geobase"
PAID_PKG = "stationnements-municipaux-tarifes-sur-rue-et-hors-rue"
AMD = "Agence de mobilité durable"

SIGN_COLUMNS: tuple[Column, ...] = (
    c("POTEAU_ID_POT", "poteau_id_pot", Col.INT, required=True),
    c("POSITION_POP", "position_pop", Col.INT),
    c("PANNEAU_ID_PAN", "panneau_id_pan", Col.INT, required=True),
    c("PANNEAU_ID_RPA", "panneau_id_rpa", Col.INT),
    c("DESCRIPTION_RPA", "description_rpa"),
    c("CODE_RPA", "code_rpa"),
    c("FLECHE_PAN", "fleche_pan", Col.INT),
    c("TOPONYME_PAN", "toponyme_pan"),
    c("DESCRIPTION_CAT", "description_cat"),
    c("POTEAU_VERSION_POT", "poteau_version_pot", Col.INT),
    c("DATE_CONCEPTION_POT", "date_conception_pot", Col.DATE),
    c("DESCRIPTION_RAC", "description_rac"),
    c("DATE_EXECUTION_ACT", "date_execution_act", Col.DATE),
    c("PAS_SUR_RUE", "pas_sur_rue", Col.FLAG),
    c("DESCRIPTION_REP", "description_rep", required=True),
    c("DESCRIPTION_RTP", "description_rtp"),
    c("X", "x_mtm8", Col.FLOAT),
    c("Y", "y_mtm8", Col.FLOAT),
    c("Longitude", "longitude", Col.FLOAT, required=True),
    c("Latitude", "latitude", Col.FLOAT, required=True),
    c("NOM_ARROND", "nom_arrond"),
)

SOURCES: tuple[Source, ...] = (
    Source(
        key="sign",
        package=SIGNS_PKG,
        resource_id="7f1d4ae9-1a12-46d7-953e-6b9c18c78680",
        path="signalisation_stationnement.csv",
        kind=Kind.CSV,
        columns=SIGN_COLUMNS,
        min_rows=100_000,
        lon_lat=("longitude", "latitude"),
    ),
    Source(
        # Road signs (not parking), same columns as the parking file. Many parking sub-plates
        # (seasons, towing, permit exemptions) are filed here: see docs/data-gaps.md.
        key="road_sign",
        package=ROAD_SIGNS_PKG,
        resource_id="1f610cd7-c85d-46d8-9c98-86e3f550ee4c",
        path="signalisation-routiere.csv",
        kind=Kind.CSV,
        columns=SIGN_COLUMNS,
        min_rows=200_000,
        lon_lat=("longitude", "latitude"),
    ),
    Source(
        key="rpa_code",
        package=SIGNS_PKG,
        resource_id="1baac760-4311-4b4f-8996-db93d348cc24",
        path="signalisation-codification-rpa.csv",
        kind=Kind.CSV,
        columns=(
            c("PANNEAU_ID_RPA", "panneau_id_rpa", Col.INT, required=True),
            c("DESCRIPTION_RPA", "description_rpa"),
            c("CODE_RPA", "code_rpa", required=True),
        ),
        min_rows=3_000,
        unique=("panneau_id_rpa",),
    ),
    Source(
        key="pole",
        package=POLES_PKG,
        resource_id="091a3d3a-716c-44d7-b1c0-3144d6953f66",
        path="poteaux-de-signalisation.csv",
        kind=Kind.CSV,
        columns=(
            c("POTEAU_ID_POT", "poteau_id_pot", Col.INT, required=True),
            c("DESCRIPTION_RTP", "description_rtp"),
            c("POTEAU_VERSION_POT", "poteau_version_pot", Col.INT),
            c("DATE_CONCEPTION_POT", "date_conception_pot", Col.DATE),
            c("PAS_SUR_RUE", "pas_sur_rue", Col.FLAG),
            c("LONGITUDE", "longitude", Col.FLOAT, required=True),
            c("LATITUDE", "latitude", Col.FLOAT, required=True),
        ),
        min_rows=150_000,
        unique=("poteau_id_pot",),
        lon_lat=("longitude", "latitude"),
    ),
    Source(
        key="street_segment",
        package=GEOBASE_PKG,
        resource_id="9d3d60d8-4e7f-493e-8d6a-dcd040319d8d",
        path="geobase.json",
        kind=Kind.GEOJSON,
        columns=(
            c("ID_TRC", "id_trc", Col.INT, required=True),
            c("DEB_GCH", "deb_gch", Col.INT),
            c("FIN_GCH", "fin_gch", Col.INT),
            c("ARR_GCH", "arr_gch"),
            c("SENS_CIR", "sens_cir", Col.INT),
            c("CLASSE", "classe", Col.INT),
            c("LIE_VOIE", "lie_voie"),
            c("TYP_VOIE", "typ_voie"),
            c("DIR_VOIE", "dir_voie"),
            c("NOM_VOIE", "nom_voie"),
            c("DEB_DRT", "deb_drt", Col.INT),
            c("FIN_DRT", "fin_drt", Col.INT),
            c("ARR_DRT", "arr_drt"),
            c("LIM_GCH", "lim_gch"),
            c("LIM_DRT", "lim_drt"),
            c("POSITION", "position", Col.INT),
            c("ODONYME", "odonyme"),
        ),
        min_rows=40_000,
        unique=("id_trc",),
    ),
    Source(
        key="paid_place",
        package=PAID_PKG,
        resource_id="32821ddd-d893-41ff-9d02-ea94fbc6c930",
        path="amd/Places.csv",
        kind=Kind.CSV,
        columns=(
            c("sNoPlace", "no_place", required=True),
            c("nLongitude", "longitude", Col.FLOAT, required=True),
            c("nLatitude", "latitude", Col.FLOAT, required=True),
            c("nPositionCentreLongitude", "centre_longitude", Col.FLOAT),
            c("nPositionCentreLatitude", "centre_latitude", Col.FLOAT),
            c("sStatut", "statut"),
            c("sGenre", "genre"),
            c("sType", "type"),
            c("sAutreTete", "autre_tete"),
            c("sNomRue", "nom_rue"),
            c("nSupVelo", "sup_velo", Col.INT),
            c("sTypeExploitation", "type_exploitation"),
            c("nTarifHoraire", "tarif_horaire_cents", Col.INT),
            c("sLocalisation", "localisation"),
            c("nTarifMax", "tarif_max_cents", Col.INT),
        ),
        min_rows=10_000,
        unique=("no_place",),
        lon_lat=("longitude", "latitude"),
        attribution=AMD,
    ),
    Source(
        key="paid_regulation",
        package=PAID_PKG,
        resource_id="6fb60df7-f1ef-4375-bc0f-c433040207a4",
        path="amd/Reglementations.csv",
        kind=Kind.CSV,
        columns=(
            c("Name", "code", required=True),
            c("Type", "type"),
            c("DateDebut", "date_debut_ddmm"),
            c("DateFin", "date_fin_ddmm"),
            c("maxHeures", "max_heures", Col.FLOAT),
        ),
        min_rows=100,
        unique=("code",),
        attribution=AMD,
    ),
    Source(
        key="paid_place_regulation",
        package=PAID_PKG,
        resource_id="e915d611-87d1-4ae1-a127-33a98ccf84f7",
        path="amd/EmplacementReglementation.csv",
        kind=Kind.CSV,
        columns=(
            c("sNoEmplacement", "no_place", required=True),
            c("sCodeAutocollant", "code", required=True),
        ),
        min_rows=10_000,
        attribution=AMD,
    ),
    Source(
        key="paid_regulation_period",
        package=PAID_PKG,
        resource_id="bd0df28d-7813-4d27-b445-129fb214f7f7",
        path="amd/ReglementationPeriode.csv",
        kind=Kind.CSV,
        columns=(
            c("sCode", "code", required=True),
            c("noPeriode", "period_id", Col.INT, required=True),
            c("sDescription", "description"),
        ),
        min_rows=100,
        attribution=AMD,
    ),
    Source(
        key="paid_period",
        package=PAID_PKG,
        resource_id="ac63b662-f3c9-4f36-960b-d47af185762b",
        path="amd/Periodes.csv",
        kind=Kind.CSV,
        columns=(
            c("nID", "period_id", Col.INT, required=True),
            c("dtHeureDebut", "heure_debut", Col.TIME),
            c("dtHeureFin", "heure_fin", Col.TIME),
            c("bLun", "lun", Col.FLAG),
            c("bMar", "mar", Col.FLAG),
            c("bMer", "mer", Col.FLAG),
            c("bJeu", "jeu", Col.FLAG),
            c("bVen", "ven", Col.FLAG),
            c("bSam", "sam", Col.FLAG),
            c("bDim", "dim", Col.FLAG),
        ),
        min_rows=100,
        unique=("period_id",),
        attribution=AMD,
    ),
    Source(
        key="paid_meter_on_street",
        package=PAID_PKG,
        resource_id="4c042ce9-6d4c-4423-894e-8fdb02dc54f9",
        path="amd/BornesSurRue.csv",
        kind=Kind.CSV,
        columns=(
            c("nNoBorne", "no_borne", required=True),  # not always numeric ("passport")
            c("sStatut", "statut"),
            c("sNomRue", "nom_rue"),
            c("sZoneGroupeCode", "zone_groupe_code"),
            c("nLongitude", "longitude", Col.FLOAT, required=True),
            c("nLatitude", "latitude", Col.FLOAT, required=True),
            c("sTypeExploitation", "type_exploitation"),
        ),
        min_rows=100,
        lon_lat=("longitude", "latitude"),
        attribution=AMD,
    ),
    Source(
        key="paid_meter_off_street",
        package=PAID_PKG,
        resource_id="405be92c-36c5-4382-8c27-b29105f13190",
        path="amd/BornesHorsRue.csv",
        kind=Kind.CSV,
        columns=(
            c("nNoBorne", "no_borne", required=True),
            c("sTerrain", "terrain"),
            c("sNomRuePrincipale", "nom_rue_principale"),
            c("sStatut", "statut"),
            c("nLongitude", "longitude", Col.FLOAT, required=True),
            c("nLatitude", "latitude", Col.FLOAT, required=True),
            c("Lun", "lun", Col.FLAG),
            c("Mar", "mar", Col.FLAG),
            c("Mer", "mer", Col.FLAG),
            c("Jeu", "jeu", Col.FLAG),
            c("Ven", "ven", Col.FLAG),
            c("Sam", "sam", Col.FLAG),
            c("Dim", "dim", Col.FLAG),
            c("dtHeureDebutAP", "heure_debut", Col.TIME),
            c("dtHeureFinAP", "heure_fin", Col.TIME),
            c("nTarifHoraire", "tarif_horaire_cents", Col.INT),
            c("nMax", "tarif_max_cents", Col.INT),
        ),
        min_rows=10,  # holds exact duplicate rows, so no uniqueness check
        lon_lat=("longitude", "latitude"),
        attribution=AMD,
    ),
    Source(
        key="paid_export_date",
        package=PAID_PKG,
        resource_id="320262ae-0522-4188-8c08-2086c7666c4c",
        path="amd/DateExportation.csv",
        kind=Kind.CSV,
        columns=(c("dDate", "export_date", Col.DATE, required=True),),
        min_rows=1,
        attribution=AMD,
    ),
)

SOURCES_BY_KEY = {s.key: s for s in SOURCES}

# Generous box around the island of Montréal (WGS84). Points outside it are data errors.
MTL_BBOX = (-74.05, 45.35, -73.40, 45.75)  # min lon, min lat, max lon, max lat
