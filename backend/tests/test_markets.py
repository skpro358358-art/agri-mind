from app.pipeline.markets import MarketRegistry, MarketRow, normalize

REG = MarketRegistry(
    markets=[MarketRow(1, "Lasalgaon", "MH", "Nashik"), MarketRow(2, "Chandwad", "MH", "Nashik"),
             MarketRow(3, "Pimpalgaon Baswant", "MH", "Nashik"), MarketRow(4, "Indore", "MP", "Indore")],
    aliases={("msamb", normalize("लासलगाव")): 1},
)


def test_normalize():
    assert normalize("Pune- Moshi") == normalize("pune -moshi") == "pune-moshi"
    assert normalize("Lasalgaon APMC") == "lasalgaon"


def test_alias_then_exact():
    assert REG.resolve("msamb", "MH", None, "लासलगाव").market_id == 1
    r = REG.resolve("datagovin", "MH", "Nashik", "LASALGAON")
    assert (r.market_id, r.method) == (1, "EXACT")


def test_fuzzy_match_and_review_queue():
    r = REG.resolve("datagovin", "MH", "Nashik", "Pimpalgaon Baswant ")
    assert r.market_id == 3
    r = REG.resolve("datagovin", "MH", "Nashik", "Chandvad")   # real data.gov.in spelling of Chandwad
    assert (r.market_id, r.method) == (2, "FUZZY")
    r = REG.resolve("datagovin", "MH", "Kolhapur", "Chandgad")  # a different town: must NOT auto-match
    assert r.market_id is None and r.suggestion == "Chandwad"


def test_state_scoping():
    assert REG.resolve("datagovin", "MP", "Indore", "Lasalgaon").market_id is None
