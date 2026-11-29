"""Integration check with two real OS pseudo-terminals, without physical devices."""
import copy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from calibration.geometry import DEFAULT_MODEL, Reference
from helper import opened
from calibration.live import sentence


def wait(predicate):
    end = time.monotonic()+4
    while not predicate():
        if time.monotonic()>end:
            raise AssertionError('Timeout waiting for paired serial observation')
        time.sleep(.02)


def main():
    pairs = [os.openpty(), os.openpty()]
    try:
        with TemporaryDirectory() as directory:
            app = opened(Path(directory))
            config = {'gnss': {'port': os.ttyname(pairs[0][1]), 'baud':4800},
                      'rns': {'port':os.ttyname(pairs[1][1]), 'baud':4800},
                      'mapping':{'sentence':'PRNS','time':1,'lp1':2,'lp2':3}, 'tolerance':2}
            # The synthetic coordinates below are explicitly SK-42.
            app.api('/api/model',{'model':copy.deepcopy(DEFAULT_MODEL)|{'gnss_datum':'sk42'}})
            app.api('/api/live/start', config)
            try:
                app.api('/api/record/start', {'name':'serial','stage':'calibration'})
                gnss = sentence('GPGGA,120000,5901.7400,N,02603.2690,E,1,10,0.9,5,M,0,M,,')+'\r\n'
                ref1, ref2 = Reference(DEFAULT_MODEL).calculate(60+1.74/60,27+3.269/60)
                rns = sentence(f'PRNS,120000,{ref1-.25:.9f},{ref2+.75:.9f}')+'\r\n'
                # Split both sentences across reads: a timeout must not discard partial frames.
                os.write(pairs[0][0], gnss[:14].encode());time.sleep(.25)
                os.write(pairs[0][0], gnss[14:].encode())
                wait(lambda: app.capture.latest is not None)
                os.write(pairs[1][0], rns[:9].encode());time.sleep(.25)
                os.write(pairs[1][0], rns[9:].encode())
                wait(lambda: len(app.capture.samples)==1)
                p = app.api('/api/record/finish', {})
                assert abs(p['stats']['lp1']['mean']-.25)<1e-7
                assert abs(p['stats']['lp2']['mean']+.75)<1e-7
                assert not p['demo']
                assert app.capture.path.stat().st_size>100
                print('PASS: two OS serial channels, fragmented NMEA, raw logging, point persistence, signed deltas.')
            finally:
                app.capture.stop()
    finally:
        for pair in pairs:
            for fd in pair:
                os.close(fd)


if __name__=='__main__':
    main()
