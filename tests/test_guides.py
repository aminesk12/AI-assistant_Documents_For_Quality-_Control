from conftest import FIXTURES, GUIDE, archive

from assistant import guides


def test_real_guide():
    chunks = guides.chunks((FIXTURES / "F12244.xml").read_bytes())
    first = chunks[0]
    assert (first.guide_id, first.updated) == ("F12244", "2025-08-25")
    assert first.url == "https://www.service-public.gouv.fr/particuliers/vosdroits/F12244"
    assert first.text.startswith("Oui, le propriétaire peut conserver un double des clés")
    assert "45 000 €" in " ".join(c.text for c in chunks)
    # menus and metadata are not answers
    assert "legifrance" not in " ".join(c.text for c in chunks)


def test_passages_keep_their_headings():
    xml = GUIDE.format(id="F1", title="Préavis", text="Règles générales du préavis de départ.").replace(
        "</Texte>", "<BlocCas><Cas><Titre><Paragraphe>Logement meublé</Paragraphe></Titre>"
        "<Paragraphe>Le délai est de 1 mois.</Paragraphe></Cas></BlocCas></Texte>")
    assert "Logement meublé :\nLe délai est de 1 mois." in guides.chunks(xml.encode())[0].text


def test_repeated_text_is_kept_once():
    paragraph = "<Paragraphe>" + "Un texte assez long pour former un passage. " * 25 + "</Paragraphe>"
    xml = GUIDE.format(id="F1", title="T", text="").replace("</Texte>", paragraph * 4 + "</Texte>")
    assert len(guides.chunks(xml.encode())) == 1


def test_an_unreadable_guide_does_not_stop_the_others(capsys):
    loaded = guides.load(archive({"F9": "<Publication><broken"}), topics=["N289"])
    assert {c.guide_id for c in loaded} == {"F12244", "F31629"}
    assert "F9.xml" in capsys.readouterr().out


def test_topics_are_filtered():
    assert guides.load(archive(), topics=["N103"]) == []
    assert len({c.guide_id for c in guides.load(archive(), topics=[])}) == 2
