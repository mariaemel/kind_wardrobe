from app.core.geocoding import _extract_coordinates


def test_extract_coordinates_from_yandex_payload() -> None:
    payload = {
        "response": {
            "GeoObjectCollection": {
                "featureMember": [
                    {
                        "GeoObject": {
                            "Point": {"pos": "60.597465 56.838011"},
                        }
                    }
                ]
            }
        }
    }

    assert _extract_coordinates(payload) == (56.838011, 60.597465)


def test_extract_coordinates_returns_none_for_empty() -> None:
    payload = {"response": {"GeoObjectCollection": {"featureMember": []}}}
    assert _extract_coordinates(payload) is None
