"""Direzione azimutale (great circle) dal proprio locatore verso il centro del paese DXCC del nominativo."""
import math

# (latitudine N, longitudine E) approssimate del centro di ogni entita' (basta per l'azimut); con cty.dat si usano le sue
COORDS = {
 "Afghanistan": (33.9, 67.7), "Aland Islands": (60.2, 20.0), "Alaska": (64.0, -150.0), "Albania": (41.1, 20.2),
 "Algeria": (28.0, 2.6), "American Samoa": (-14.3, -170.7), "Andorra": (42.5, 1.5), "Angola": (-12.3, 17.5),
 "Anguilla": (18.2, -63.0), "Antarctica": (-80.0, 0.0), "Antigua & Barbuda": (17.1, -61.8), "Argentina": (-34.0, -64.0),
 "Armenia": (40.2, 44.9), "Aruba": (12.5, -70.0), "Ascension Island": (-7.9, -14.4), "Asiatic Russia": (60.0, 95.0),
 "Asiatic Turkey": (39.0, 35.0), "Australia": (-25.0, 134.0), "Austria": (47.5, 14.5), "Azerbaijan": (40.4, 47.7),
 "Azores": (38.7, -27.2), "Bahamas": (25.0, -77.4), "Bahrain": (26.0, 50.6), "Balearic Islands": (39.6, 2.9),
 "Bangladesh": (23.7, 90.4), "Barbados": (13.2, -59.5), "Belarus": (53.7, 27.9), "Belgium": (50.6, 4.7),
 "Belize": (17.2, -88.7), "Bermuda": (32.3, -64.8), "Bhutan": (27.4, 90.4), "Bolivia": (-16.7, -64.7),
 "Bonaire": (12.2, -68.3), "Bosnia-Herzegovina": (44.2, 17.8), "Botswana": (-22.3, 24.7), "Bouvet": (-54.4, 3.4),
 "Brazil": (-10.0, -52.0), "British Virgin Islands": (18.4, -64.6), "Brunei": (4.5, 114.7), "Bulgaria": (42.7, 25.3),
 "Burundi": (-3.4, 29.9), "Cambodia": (12.6, 104.9), "Cameroon": (5.7, 12.7), "Canada": (56.0, -100.0),
 "Canary Islands": (28.3, -15.9), "Cape Verde": (16.0, -24.0), "Cayman Islands": (19.3, -81.2), "Ceuta & Melilla": (35.9, -5.3),
 "Chile": (-33.5, -70.7), "China": (35.0, 103.0), "Christmas Island": (-10.5, 105.6), "Cocos-Keeling Islands": (-12.1, 96.9),
 "Colombia": (4.6, -74.1), "Congo": (-1.0, 15.8), "Cook Islands": (-21.2, -159.8), "Corsica": (42.0, 9.0),
 "Costa Rica": (9.9, -84.1), "Crete": (35.2, 24.9), "Croatia": (45.2, 15.5), "Cuba": (21.5, -79.0),
 "Curacao": (12.2, -69.0), "Cyprus": (35.0, 33.2), "Czech Republic": (49.8, 15.5), "DR Congo": (-2.9, 23.7),
 "Denmark": (56.0, 10.0), "Dodecanese": (36.4, 28.2), "Dominican Republic": (18.9, -70.2), "Dominica": (15.4, -61.4),
 "East Malaysia": (3.5, 113.0), "Ecuador": (-1.8, -78.2), "Egypt": (26.8, 30.8), "El Salvador": (13.7, -88.9),
 "England": (52.8, -1.5), "Estonia": (58.7, 25.5), "Eswatini": (-26.5, 31.5), "Ethiopia": (9.1, 40.5),
 "European Russia": (56.0, 40.0), "European Turkey": (41.2, 28.0), "Falkland Islands": (-51.7, -59.0), "Faroe Islands": (62.0, -6.9),
 "Fiji": (-17.7, 178.0), "Finland": (62.0, 26.0), "France": (46.6, 2.5), "French Guiana": (4.0, -53.0),
 "French Polynesia": (-17.6, -149.5), "Gabon": (-0.8, 11.6), "Galapagos Islands": (-0.8, -90.4), "Georgia": (42.0, 43.5),
 "Germany": (51.0, 10.5), "Ghana": (7.9, -1.0), "Gibraltar": (36.1, -5.4), "Greece": (39.0, 22.0),
 "Greenland": (72.0, -40.0), "Grenada": (12.1, -61.7), "Guadeloupe": (16.2, -61.6), "Guam": (13.4, 144.8),
 "Guatemala": (15.5, -90.3), "Guernsey": (49.5, -2.6), "Guyana": (4.9, -58.9), "Haiti": (19.0, -72.3),
 "Hawaii": (20.8, -156.3), "Heard Island": (-53.1, 73.5), "Honduras": (14.8, -86.6), "Hong Kong": (22.3, 114.2),
 "Hungary": (47.2, 19.5), "Iceland": (64.9, -18.5), "India": (22.0, 79.0), "Indonesia": (-2.5, 118.0),
 "Iran": (32.4, 53.7), "Iraq": (33.2, 43.7), "Ireland": (53.2, -8.0), "Isle of Man": (54.2, -4.5),
 "Israel": (31.5, 34.9), "Italy": (42.8, 12.5), "Ivory Coast": (7.5, -5.5), "Jamaica": (18.1, -77.3),
 "Jan Mayen": (71.0, -8.3), "Japan": (36.0, 138.0), "Jersey": (49.2, -2.1), "Jordan": (31.2, 36.5),
 "Kaliningrad": (54.7, 20.5), "Kazakhstan": (48.0, 67.0), "Kenya": (0.0, 37.9), "Kiribati": (1.9, -157.4),
 "Kosovo": (42.6, 20.9), "Kuwait": (29.3, 47.5), "Kyrgyzstan": (41.2, 74.8), "Laos": (19.9, 102.5),
 "Latvia": (56.9, 24.6), "Lebanon": (33.9, 35.9), "Lesotho": (-29.6, 28.2), "Libya": (27.0, 17.0),
 "Liechtenstein": (47.2, 9.6), "Lithuania": (55.2, 23.9), "Lord Howe Island": (-31.5, 159.1), "Luxembourg": (49.8, 6.1),
 "Macao": (22.2, 113.5), "Macquarie Island": (-54.6, 158.9), "Madagascar": (-18.8, 46.9), "Madeira Islands": (32.7, -17.0),
 "Malawi": (-13.3, 34.3), "Malaysia": (4.2, 102.0), "Maldives": (3.2, 73.2), "Mali": (17.6, -4.0),
 "Malta": (35.9, 14.4), "Market Reef": (60.3, 19.1), "Marshall Islands": (7.1, 171.2), "Martinique": (14.6, -61.0),
 "Mauritius": (-20.3, 57.6), "Mayotte": (-12.8, 45.2), "Mexico": (23.6, -102.5), "Micronesia": (6.9, 158.2),
 "Moldova": (47.0, 28.5), "Monaco": (43.7, 7.4), "Mongolia": (46.9, 103.8), "Montenegro": (42.7, 19.4),
 "Montserrat": (16.7, -62.2), "Morocco": (31.8, -7.1), "Mozambique": (-18.7, 35.5), "Myanmar": (21.9, 95.9),
 "Namibia": (-22.0, 17.1), "Nauru": (-0.5, 166.9), "Nepal": (28.4, 84.1), "Netherlands": (52.2, 5.5),
 "New Caledonia": (-21.3, 165.5), "New Zealand": (-41.0, 174.0), "Nicaragua": (12.9, -85.2), "Nigeria": (9.1, 8.7),
 "Norfolk Island": (-29.0, 167.9), "North Korea": (40.3, 127.5), "North Macedonia": (41.6, 21.7), "Northern Ireland": (54.6, -6.7),
 "Northern Mariana Islands": (15.2, 145.7), "Norway": (62.0, 10.0), "Ogasawara": (27.1, 142.2), "Oman": (21.5, 55.9),
 "Pakistan": (30.4, 69.3), "Palau": (7.5, 134.6), "Panama": (8.5, -80.8), "Papua New Guinea": (-6.3, 143.9),
 "Paraguay": (-23.4, -58.4), "Peru": (-9.2, -75.0), "Philippines": (12.9, 121.8), "Poland": (52.0, 19.1),
 "Portugal": (39.5, -8.0), "Puerto Rico": (18.2, -66.5), "Qatar": (25.3, 51.2), "Reunion Island": (-21.1, 55.5),
 "Romania": (45.9, 25.0), "Rwanda": (-1.9, 29.9), "Samoa": (-13.8, -172.1), "San Marino": (43.9, 12.5),
 "Sardinia": (40.1, 9.0), "Saudi Arabia": (24.0, 45.0), "Scotland": (56.8, -4.2), "Senegal": (14.5, -14.5),
 "Serbia": (44.0, 21.0), "Seychelles": (-4.7, 55.5), "Singapore": (1.35, 103.8), "Sint Maarten": (18.0, -63.1),
 "Slovak Republic": (48.7, 19.7), "Slovenia": (46.1, 14.8), "Solomon Islands": (-9.6, 160.2), "South Africa": (-29.0, 24.0),
 "South Korea": (36.5, 127.9), "Sovereign Military Order of Malta": (41.9, 12.5), "Spain": (40.0, -3.7), "Sri Lanka": (7.9, 80.7),
 "St. Barthelemy": (17.9, -62.8), "St. Helena": (-15.9, -5.7), "St. Kitts & Nevis": (17.3, -62.7), "St. Lucia": (13.9, -61.0),
 "St. Martin": (18.1, -63.0), "St. Pierre & Miquelon": (46.8, -56.2), "St. Vincent": (13.2, -61.2), "Sudan": (15.6, 30.0),
 "Suriname": (4.0, -56.0), "Svalbard": (78.5, 16.0), "Sweden": (62.0, 15.0), "Switzerland": (46.8, 8.2),
 "Syria": (35.0, 38.5), "Taiwan": (23.7, 121.0), "Tajikistan": (38.9, 71.0), "Tanzania": (-6.4, 34.9),
 "Thailand": (15.9, 101.0), "Tonga": (-20.0, -175.0), "Trinidad & Tobago": (10.5, -61.3), "Tristan da Cunha": (-37.1, -12.3),
 "Tunisia": (34.0, 9.0), "Turkmenistan": (39.0, 59.6), "Turks & Caicos": (21.8, -71.8), "Tuvalu": (-8.5, 179.2),
 "US Virgin Islands": (18.3, -64.9), "Uganda": (1.4, 32.3), "Ukraine": (49.0, 31.5), "United Arab Emirates": (24.0, 54.0),
 "United States": (39.0, -98.0), "Uruguay": (-33.0, -56.0), "Uzbekistan": (41.4, 64.6), "Vanuatu": (-16.0, 167.0),
 "Vatican": (41.9, 12.45), "Venezuela": (7.0, -66.0), "Vietnam": (16.0, 107.8), "Wales": (52.3, -3.7),
 "Wallis & Futuna": (-13.8, -177.1), "Yemen": (15.6, 48.5), "Zambia": (-13.5, 27.8), "Zimbabwe": (-19.0, 29.9),
}


def grid_to_latlon(grid):
    """Locatore Maidenhead (4/6/8 caratteri) -> (lat, lon) del centro; None se non valido."""
    g = (grid or "").strip().upper()
    try:
        if len(g) < 4 or not ("A" <= g[0] <= "R" and "A" <= g[1] <= "R" and g[2].isdigit() and g[3].isdigit()):
            return None
        lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2
        lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3])
        if len(g) >= 6 and "A" <= g[4] <= "X" and "A" <= g[5] <= "X":
            lon += (ord(g[4]) - 65) * (2 / 24) + 1 / 24
            lat += (ord(g[5]) - 65) * (1 / 24) + 1 / 48
        else:
            lon += 1.0
            lat += 0.5
        return lat, lon
    except (IndexError, ValueError):
        return None


def bearing(a, b):
    """Azimut iniziale (gradi 0-359) da a=(lat,lon) a b=(lat,lon) lungo il cerchio massimo."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return int(round((math.degrees(math.atan2(y, x)) + 360.0) % 360.0)) % 360


def distance_km(a, b):
    """Distanza sul cerchio massimo (km) tra a=(lat,lon) e b=(lat,lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return int(round(2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))))
