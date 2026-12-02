"""City -> country for the search form: typing a known city picks the country. Offline, no lookup service.
Keys are normalised with entity_key, so 'İstanbul', 'istanbul' and 'ISTANBUL' match. Ambiguous names that
exist in several countries (Santiago, Córdoba, Valencia in Venezuela, ...) map to the medical-tourism city."""
from .store import entity_key

_CITIES = {
    "Turkey": "Istanbul Ankara Izmir Antalya Bursa Adana Konya Gaziantep Kayseri Mersin Eskisehir Trabzon Samsun "
              "Denizli Mugla Bodrum Alanya Fethiye Marmaris Kocaeli Izmit Sakarya Diyarbakir Erzurum Malatya Tekirdag",
    "Poland": "Warsaw Warszawa Krakow Wroclaw Poznan Gdansk Gdynia Lodz Szczecin Katowice Lublin Bydgoszcz",
    "Hungary": "Budapest Debrecen Szeged Gyor Pecs Sopron Miskolc",
    "Czechia": "Prague Praha Brno Ostrava Plzen",
    "Croatia": "Zagreb Split Rijeka Dubrovnik Zadar",
    "Lithuania": "Vilnius Kaunas Klaipeda",
    "Latvia": "Riga",
    "Albania": "Tirana Durres",
    "Serbia": "Belgrade Beograd Novi_Sad Nis",
    "Georgia": "Tbilisi Batumi Kutaisi",
    "Greece": "Athens Athina Thessaloniki Heraklion",
    "Spain": "Madrid Barcelona Valencia Seville Sevilla Malaga Marbella Alicante Bilbao",
    "Portugal": "Lisbon Lisboa Porto Faro",
    "Germany": "Berlin Munich Munchen Muenchen Hamburg Frankfurt Cologne Koln Koeln Dusseldorf Stuttgart",
    "United Kingdom": "London Manchester Birmingham Glasgow Edinburgh Liverpool Leeds",
    "Mexico": "Mexico_City Ciudad_de_Mexico Tijuana Cancun Guadalajara Monterrey Mexicali Puerto_Vallarta",
    "Colombia": "Bogota Medellin Cali Cartagena Barranquilla",
    "Costa Rica": "San_Jose",
    "Dominican Republic": "Santo_Domingo Punta_Cana",
    "Brazil": "Sao_Paulo Rio_de_Janeiro Brasilia Belo_Horizonte",
    "Argentina": "Buenos_Aires",
    "Thailand": "Bangkok Phuket Pattaya Chiang_Mai",
    "South Korea": "Seoul Busan Incheon",
    "Malaysia": "Kuala_Lumpur Penang Johor_Bahru",
    "Singapore": "Singapore",
    "India": "Mumbai Delhi New_Delhi Chennai Bangalore Bengaluru Hyderabad Kolkata",
    "Iran": "Tehran Shiraz Mashhad Isfahan",
    "United Arab Emirates": "Dubai Abu_Dhabi Sharjah",
    "Jordan": "Amman",
    "Egypt": "Cairo Alexandria",
    "Tunisia": "Tunis Sousse",
    "Morocco": "Casablanca Marrakech Marrakesh Rabat",
}
CITY_COUNTRY = {entity_key(city.replace("_", " ")): country
                for country, cities in _CITIES.items() for city in cities.split()}


def country_for(city: str) -> str | None:
    """Country of a known city, or None (the form then keeps whatever country is selected)."""
    return CITY_COUNTRY.get(entity_key(city or ""))
