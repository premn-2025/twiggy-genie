"""Areas people can choose for delivery, with the middle of each one. The delivery time is worked out from there.

A fixed list means nobody's address is ever sent to a map service. Coordinates: OpenStreetMap contributors, looked up once on 21 Dec 2026.
web/lib/areas.ts has the same names for the form, and a test checks that they match.
"""

AREAS = {
    "Bengaluru": {
        "BTM Layout": (12.914, 77.61), "Basavanagudi": (12.942, 77.576), "Frazer Town": (12.998, 77.614), "HSR Layout": (12.912, 77.639),
        "Hebbal": (13.038, 77.592), "Indiranagar": (12.973, 77.64), "Jayanagar": (12.929, 77.582), "Koramangala": (12.936, 77.624),
        "Malleshwaram": (13.003, 77.57), "Rajajinagar": (13.001, 77.55), "Ulsoor": (12.978, 77.625), "Yeshwanthpur": (13.018, 77.556),
    },
    "Chennai": {
        "Adyar": (13.006, 80.258), "Anna Nagar": (13.088, 80.207), "Egmore": (13.073, 80.258), "Guindy": (13.009, 80.213),
        "Kodambakkam": (13.049, 80.224), "Mylapore": (13.032, 80.27), "Nungambakkam": (13.062, 80.24), "Perambur": (13.113, 80.242),
        "Royapuram": (13.104, 80.294), "T. Nagar": (13.039, 80.234), "Triplicane": (13.06, 80.275), "Velachery": (12.977, 80.221),
    },
    "Delhi": {
        "Chandni Chowk": (28.656, 77.232), "Civil Lines": (28.681, 77.223), "Connaught Place": (28.632, 77.219), "Defence Colony": (28.571, 77.233),
        "Greater Kailash": (28.542, 77.238), "Green Park": (28.556, 77.204), "Hauz Khas": (28.55, 77.208), "Karol Bagh": (28.653, 77.189),
        "Lajpat Nagar": (28.566, 77.243), "Paharganj": (28.641, 77.214), "Rajouri Garden": (28.651, 77.124), "Saket": (28.521, 77.202),
    },
    "Hyderabad": {
        "Abids": (17.389, 78.477), "Ameerpet": (17.438, 78.448), "Banjara Hills": (17.418, 78.44), "Begumpet": (17.446, 78.463),
        "Charminar": (17.362, 78.475), "Dilsukhnagar": (17.368, 78.523), "Himayatnagar": (17.404, 78.488), "Jubilee Hills": (17.431, 78.41),
        "Kukatpally": (17.493, 78.405), "Malakpet": (17.374, 78.5), "Mehdipatnam": (17.394, 78.434), "Secunderabad": (17.434, 78.501),
    },
    "Mumbai": {
        "Andheri East": (19.116, 72.854), "Bandra West": (19.058, 72.83), "Chembur": (19.055, 72.898), "Dadar": (19.017, 72.843),
        "Ghatkopar": (19.086, 72.908), "Juhu": (19.107, 72.828), "Kurla": (19.065, 72.879), "Powai": (19.119, 72.907),
        "Santacruz": (19.08, 72.847), "Sion": (19.047, 72.863), "Vile Parle": (19.1, 72.844), "Worli": (19.012, 72.818),
    },
    "Pune": {
        "Aundh": (18.562, 73.81), "Baner": (18.559, 73.785), "Camp": (18.522, 73.872), "Deccan Gymkhana": (18.516, 73.841),
        "Hadapsar": (18.527, 73.928), "Kalyani Nagar": (18.548, 73.903), "Katraj": (18.454, 73.856), "Koregaon Park": (18.537, 73.893),
        "Kothrud": (18.507, 73.806), "Shivajinagar": (18.533, 73.851), "Swargate": (18.5, 73.853), "Viman Nagar": (18.57, 73.913),
    },
}
