# HYG bright-star supplement

Data: HYG Database v4.1 by David Nash / Astronexus and contributors.
Original: https://github.com/astronexus/HYG-Database/blob/main/hyg/CURRENT/hygdata_v41.csv
Original Git blob: ba2dec4eb0f6768914c7fc1051258100214ddf84.
License: Creative Commons Attribution-ShareAlike 4.0 International
(https://creativecommons.org/licenses/by-sa/4.0/).
The adapted data file hyg_bright.csv.gz is distributed under the same license.

Changes: select non-Sun rows with Johnson V magnitude <=9, positive distance
less than 100,000 pc (exclude the missing-distance sentinel), and RA/Dec.
Keep HYG ID, HIP ID, proper name, J2000 RA (hours), declination (degrees),
distance (pc), proper motions (mas/year), radial velocity (km/s), V magnitude,
B-V and catalogue luminosity. Only those columns are retained; gzip compressed.
78,163 rows before overlap removal. The coordinates and magnitudes were not
randomized or replaced. HYG compiles Hipparcos, Yale Bright Star and Gliese data.
Radial velocities recorded as zero can mean unavailable; no measurement is
invented. Colour and stellar radius derived from B-V and luminosity in the
simulator are estimates. The source may contain uncertain distances and
multiple systems. Cross-identification against Gaia and seed stars is
approximate, using J2000 direction and distance.
