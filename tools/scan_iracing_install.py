"""Build an owned-content file from a local iRacing install, for the site's Import button.

The iRacing updater only downloads content you own, so the folders under
<install>/cars and <install>/tracks are a good list of your cars and tracks.

Usage (from the project root):
    python tools/scan_iracing_install.py
    python tools/scan_iracing_install.py --install "D:/Games/iRacing" --out my-content.json

Then open the site -> My content -> Import, and pick the output file.

FOLDER_MAP below links iRacing's folder names (and variant subfolders) to the ids in
data/schedule.json. Folders that aren't in the map are listed so the map can be extended.
"""

import argparse
import json
import os
import sys

# folder -> schedule ids. A "folder/subfolder" key only counts when that variant is installed.
CAR_MAP = {
    'acuransxevo22gt3': ['acura-nsx-gt3-evo-22'],
    'amvantageevogt3': ['aston-martin-vantage-gt3-evo'],
    'audir8lmsevo2gt3': ['audi-r8-lms-evo-ii-gt3'],
    'audirs3lmsgen2': ['audi-rs3-lms-gen2-tcr'],
    'bmwm2g87': ['bmw-m2-racing-g87'],
    'bmwm4gt3': ['bmw-m4-gt3-evo'],          # the EVO update replaced the original M4 GT3 for owners
    'cadillacctsvr': ['cadillac-cts-v-racecar'],
    'chevyvettez06rgt3': ['chevrolet-corvette-z06-gt3-r'],
    'crosscartn11': ['fia-cross-car'],
    'dallaradw12': ['legacy-dallara-dw12'],
    'dirtmicrosprint/nonwinged': ['dirt-micro-sprint-car-non-winged'],
    'dirtmicrosprint/winged': ['dirt-micro-sprint-car-winged'],
    'dirtministock': ['dirt-mini-stock'],
    'dirtstreetstock': ['dirt-street-stock'],
    'dirtumpmod': ['dirt-ump-modified'],
    'ferrari296gt3': ['ferrari-296-gt3'],
    'fordmustanggt3': ['ford-mustang-gt3'],
    'formulair04': ['fia-f4'],               # iRacing's FIA F4 ("Formula iR-04")
    'formulavee': ['formula-vee-classic', 'formula-vee-conqueror', 'formula-vee-sabre'],
    'hondacivictyper': ['honda-civic-type-r-tcr'],
    'hyundaielantracn7': ['hyundai-elantra-n-tcr'],
    'hyundaivelostern': ['hyundai-veloster-n-tcr'],
    'kiaoptima': ['kia-optima'],
    'lamborghinievogt3': ['lamborghini-huracan-gt3-evo'],
    'legends/ford34c': ['legends-ford-34-coupe'],
    'legends/dirtford34c': ['dirt-legends-ford-34-coupe'],
    'mclaren720sgt3': ['mclaren-720s-gt3-evo'],
    'mercedesamgevogt3': ['mercedes-amg-gt3-2020'],
    'ministock': ['mini-stock'],
    'mx5/mx52016': ['global-mazda-mx-5-cup'],
    'mx5/cup': ['legacy-mazda-mx-5-cup-2010'],
    'mx5/roadster': ['legacy-mazda-mx-5-roadster-2010'],
    'porsche718gt4': ['porsche-718-cayman-gt4-clubsport-mr'],
    'porsche9922cup': ['porsche-911-cup-992-2'],
    'porsche992cup': ['legacy-porsche-911-gt3-cup-992-1'],
    'porsche992rgt3': ['porsche-911-gt3-r-992'],
    'protrucks/pro2lite': ['lucas-oil-off-road-pro-2-lite'],
    'protrucks/pro2': ['lucas-oil-off-road-pro-2-truck'],
    'protrucks/pro4': ['lucas-oil-off-road-pro-4-truck'],
    'radical/sr8': ['radical-sr8'],
    'radical/sr10': ['radical-sr10'],
    'raygr22': ['ray-ff1600'],
    'rt2000': ['skip-barber-formula-2000'],
    'specracer': ['scca-spec-racer-ford'],
    'streetstock': ['street-stock-casino-m2', 'street-stock-eagle-t3', 'street-stock-panther-c1'],
    'toyotagr86': ['toyota-gr86'],
    'trucks/silverado': ['legacy-nascar-truck-chevrolet-silverado-2008'],
    'usf2000usf17': ['usf-2000'],
    'vwbeetlegrc': ['vw-beetle'],
    'vwbeetlegrc/lite': ['vw-beetle-lite'],
}

TRACK_MAP = {
    'bathurst': ['mount-panorama-circuit'],
    'belleisle': ['detroit-grand-prix-at-belle-isle'],
    'brandshatch': ['brands-hatch-circuit'],
    'charlotte': ['charlotte-motor-speedway'],
    'concordhalf': ['concord-speedway'],
    'cota': ['circuit-of-the-americas'],
    'daytona': ['daytona-international-speedway'],
    'daytona/rallycross': ['daytona-rallycross-and-dirt-road'],
    'fuji': ['fuji-international-speedway'],
    'hockenheim': ['hockenheimring-baden-wurttemberg'],
    'hungaroring': ['hungaroring'],
    'imola': ['autodromo-internazionale-enzo-e-dino-ferrari'],
    'indianapolis': ['indianapolis-motor-speedway'],
    'interlagos': ['autodromo-jose-carlos-pace'],
    'jerez': ['circuito-de-jerez'],
    'knockhill': ['knockhill-racing-circuit'],
    'langley': ['langley-speedway'],
    'lanier': ['lanier-national-speedway'],
    'ledenon': ['circuit-de-ledenon'],
    'limaland': ['limaland-motorsports-park'],
    'limerock': ['lime-rock-park'],
    'longbeach': ['long-beach-street-circuit'],
    'monza': ['autodromo-nazionale-monza'],
    'navarra': ['circuito-de-navarra'],
    'nurburgring/gp': ['nurburgring-grand-prix-strecke'],
    'nurburgring/nordschleife': ['nurburgring-nordschleife'],
    'nurburgring/combined': ['nurburgring-combined'],
    'okayama': ['okayama-international-circuit'],
    'oran': ['oran-park-raceway'],
    'oschersleben': ['motorsport-arena-oschersleben'],
    'oulton': ['oulton-park-circuit'],
    'oxford': ['oxford-plains-speedway'],
    'phoenix': ['legacy-phoenix-raceway'],   # the 2008 layout; current Phoenix is a separate folder
    'roadamerica': ['road-america'],
    'roadatlanta': ['road-atlanta'],
    'rudskogen': ['rudskogen-motorsenter'],
    'sebring': ['sebring-international-raceway'],
    'silverstone': ['silverstone-circuit'],
    'snetterton': ['snetterton-circuit'],
    'southboston': ['south-boston-speedway'],
    'southernnational': ['southern-national-motorsports-park'],
    'spa': ['circuit-de-spa-francorchamps'],
    'spielberg': ['red-bull-ring'],
    'summit': ['summit-point-raceway'],
    'suzuka': ['suzuka-international-racing-course'],
    'thompson': ['thompson-speedway-motorsports-park'],
    'tsukuba': ['tsukuba-circuit'],
    'virginia': ['virginia-international-raceway'],
    'watkinsglen': ['watkins-glen-international'],
    'wildwest': ['wild-west-motorsports-park'],
    'winton': ['winton-motor-raceway'],
    'zandvoort': ['circuit-zandvoort'],
}

# Installed folders that aren't racing content, or aren't used by any current series.
IGNORE = {'safety', 'skidpad'}


def installed(root):
    """Set of 'folder' and 'folder/subfolder' names that exist under root."""
    found = set()
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        found.add(name)
        for sub in os.listdir(path):
            if os.path.isdir(os.path.join(path, sub)):
                found.add(name + '/' + sub)
    return found


def resolve(found, mapping):
    ids, unmapped = set(), []
    for key, targets in mapping.items():
        if key in found:
            ids.update(targets)
    for name in sorted(n for n in found if '/' not in n):
        if name in IGNORE:
            continue
        if not any(k == name or k.startswith(name + '/') for k in mapping):
            unmapped.append(name)
    return ids, unmapped


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--install', default=r'C:\Program Files (x86)\iRacing')
    ap.add_argument('--schedule', default=os.path.join('data', 'schedule.json'))
    ap.add_argument('--out', default='my-content.json')
    args = ap.parse_args()

    with open(args.schedule, encoding='utf-8') as f:
        schedule = json.load(f)

    cars, cars_unmapped = resolve(installed(os.path.join(args.install, 'cars')), CAR_MAP)
    tracks, tracks_unmapped = resolve(installed(os.path.join(args.install, 'tracks')), TRACK_MAP)

    # Keep ids the current schedule knows; free content is owned by everyone already.
    unknown = sorted((cars - set(schedule['cars'])) | (tracks - set(schedule['tracks'])))
    cars = sorted(c for c in cars if c in schedule['cars'] and not schedule['cars'][c].get('free'))
    tracks = sorted(t for t in tracks if t in schedule['tracks'] and not schedule['tracks'][t].get('free'))

    with open(args.out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'tracks': tracks, 'cars': cars}, f, indent=2)
        f.write('\n')

    print('Wrote {}: {} tracks, {} cars (free content left out)'.format(args.out, len(tracks), len(cars)))
    if cars_unmapped or tracks_unmapped:
        print('Installed but not mapped (not in this season, or the map needs an entry):')
        print('  cars:   ' + ', '.join(cars_unmapped))
        print('  tracks: ' + ', '.join(tracks_unmapped))
    if unknown:
        print('Mapped ids not in this season\'s schedule: ' + ', '.join(unknown))
    return 0


if __name__ == '__main__':
    sys.exit(main())
