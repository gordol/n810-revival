"""Reduce public Census ACS estimates to household sampling cutoffs by ZCTA."""
import json
import sys
from urllib.request import Request,urlopen

RELEASE='acs2024_5yr'
URL=('https://api.censusreporter.org/1.0/data/show/'+RELEASE+
     '?table_ids=B11001,B05002,B19001&geo_ids=860%7C04000US')


def cutoffs(row):
    # Keep the population, household type and income denominators separate.
    # Do not extrapolate from a handful of households or suppressed cells.
    def counts(table,n):
        cells=row[table]['estimate']
        return [cells[table+f'{i:03}'] for i in range(1,n+1)]
    homes=counts('B11001',9)
    born=counts('B05002',3)
    income=counts('B19001',17)
    if any(n is None or n<0 for n in homes+born+income):return
    if min(homes[0],income[0],born[0])<100:return
    def share(n,total):
        if n>total:raise ValueError('Inconsistent Census total')
        return round(1000*n/total)
    alone=homes[7]
    return (share(alone,homes[0]),share(alone+homes[8],homes[0]),
            share(alone+homes[8]+homes[2],homes[0]),share(born[2],born[0]),
            share(sum(income[1:10]),income[0]),share(sum(income[1:15]),income[0]))


def compile_states(states):
    result={}
    for state in states:
        if len(state)!=2 or not state.isdigit():raise ValueError('Expected state FIPS')
        with urlopen(Request(URL+state,headers={"User-Agent":"Pocket scenery compiler (github.com/gordol/n810-revival)"}),timeout=90) as stream:data=json.load(stream)
        if data['release']['id']!=RELEASE:raise ValueError('Wrong ACS release')
        for key,row in data['data'].items():
            zone=key.removeprefix('86000US')
            if len(zone)!=5 or not zone.isdigit():raise ValueError('Expected ZCTA')
            values=cutoffs(row)
            if values:result[zone]=values
    for zone,values in sorted(result.items()):print(zone,*values,sep='\t')


if __name__=='__main__':compile_states(sys.argv[1:] or ['01','53'])
