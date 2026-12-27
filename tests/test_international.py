from datetime import datetime, timezone
from pathlib import Path
import json

import numpy as np
import pytest

from universe.astronomy import international as i
from universe.astronomy.international_ephemeris import (
    BODIES, available_kernels, compare_states, epoch_seconds, kernel_states,
)
from universe.astronomy.solar_system import KernelEphemeris, SolarSystem, solar_id

EPOCH=datetime(2026,12,27,12,tzinfo=timezone.utc)


def test_archive_receipt_detects_local_modification(tmp_path):
    p=tmp_path/"test.bsp"
    p.write_bytes(b"test")
    i.record(p,i.ARCHIVES[0])
    assert i.verified(p,i.ARCHIVES[0].url)
    assert not i.verified(p,i.ARCHIVES[1].url)
    p.write_bytes(b"changed")
    assert not i.verified(p,i.ARCHIVES[0].url)


def test_bundled_lamost_observations(tmp_path):
    rows=i.load_lamost_sample(tmp_path)
    assert len(rows)==256
    assert len({r["name"] for r in rows})==256
    assert len({r["obsid"] for r in rows})==256
    assert all(0<=r["ra"]<360 and -90<=r["dec"]<=90 and r["z"]>0 for r in rows)
    entries=i.lamost_entries(tmp_path)
    assert len(entries)==256
    assert all("No present-day 3D position" in e.facts[-1] for e in entries)
    assert len(i.sample_lamost(rows,32))==32
    assert i.sample_lamost(rows,32)==i.sample_lamost(list(reversed(rows)),32)
    merged=i.combined_scientific_entries(tmp_path)
    assert sum(e.name=="3C 48" for e in merged)==1
    assert not any(e.name=="LAMOST J013741.30+330935.0" for e in merged)
    three_c_48=next(e for e in merged if e.name=="3C 48")
    assert "LAMOST J013741.30+330935.0" in three_c_48.aliases
    assert i.LAMOST_REFERENCE in three_c_48.sources


def test_bundled_jaxa_measurement(tmp_path):
    entry=i.ryugu_entry(tmp_path)
    assert entry.name=="162173 Ryugu"
    assert "49,152" in entry.facts[0]
    assert "no flight marker" in entry.facts[-1]
    with pytest.raises(ValueError):
        p=tmp_path/"bad.obj"
        p.write_text("v 1 1 1\nf 1 2 3\n")
        i.ryugu_shape_summary(p)


def test_catalogue_name_only_and_duplicate_rejection():
    nasa={"pl_name":"Example b","hostname":"Example","pl_orbper":"10","pl_orbpererr1":"0.1",
          "pl_orbsmax":"2","pl_orbeccen":"0.2"}
    eu={"name":"example  b","planet_status":"Confirmed","orbital_period":"10.2","orbital_period_error_min":"-0.1",
        "orbital_period_error_max":"0.3","semi_major_axis":"2.2","eccentricity":""}
    cat=i.index_eu_catalog([eu,{"name":"Example","planet_status":"Confirmed"},
        {"name":"Example c","planet_status":"Candidate"}])
    match=i.compare_planet(nasa,cat)
    assert len(match["comparisons"])==2
    assert match["comparisons"][0]["difference"]==pytest.approx(.2)
    assert match["comparisons"][0]["nasa_error_positive"]==.1
    assert match["comparisons"][0]["eu_error"]==.3
    assert not i.index_eu_catalog([eu,dict(eu)])
    assert i.compare_planet(nasa,i.index_eu_catalog([{"name":"Example","planet_status":"Confirmed"}])) is None


def test_comparison_distinguishes_common_origin_offset():
    first={"sun":np.zeros(6),"earth":np.array([100.,200.,300.,1.,2.,3.])}
    shift=np.array([1000.,2000.,3000.,0.,0.,0.])
    second={k:v+shift for k,v in first.items()}
    row=next(r for r in compare_states({"a":first,"b":second}) if r["body"]=="earth")
    assert row["position_difference_m"]==pytest.approx(np.linalg.norm(shift))
    assert row["sun_relative_difference_m"]==0
    assert row["velocity_difference_m_s"]==0


def test_tdb_epoch_requires_timezone():
    with pytest.raises(ValueError):
        epoch_seconds(datetime(2026,12,27))
    assert epoch_seconds(EPOCH)>0


def test_real_local_ephemerides_when_downloaded():
    paths=available_kernels()
    if len(paths)<3:
        pytest.skip("Optional local JPL, Russian and French original archives not installed")
    states={a.name:kernel_states(path,EPOCH) for a,path in paths}
    rows=compare_states(states)
    assert len(rows)==3*len(BODIES)
    assert all(np.isfinite(row["position_difference_m"]) for row in rows)
    assert 0<max(r["sun_relative_difference_m"] for r in rows if r["body"]=="earth")<1000
    jpl=SolarSystem(KernelEphemeris(paths[0][1])).snapshot(EPOCH)
    for k in ("earth","moon","neptune","pluto"):
        state=jpl.get_object(solar_id(k)).state
        assert np.allclose(state.position_m,states[paths[0][0].name][k][:3])
        assert "DE440s" in state.provenance.source
    assert "barycenter" in jpl.get_object(solar_id("pluto")).state.provenance.source


def test_real_local_mars_texture_when_downloaded():
    from universe.rendering.texture_catalog import TIANWEN_MARS, asset_source, valid_texture, asset_path
    p=i.DIRECTORY/i.ARCHIVES[5].filename
    if not i.verified(p,i.ARCHIVES[5].url):
        pytest.skip("Optional original Mars HiPS archive not installed")
    image,count=i.mars_equirectangular(p,width=512)
    assert image.size==(512,256)
    assert count<512*256*.001
    assert np.asarray(image).std()>10
    source=asset_source("mars")
    assert source==TIANWEN_MARS
    assert valid_texture(asset_path(source))


def test_archive_tls_context_requires_valid_certificate_and_hostname():
    import ssl

    context=i.archive_https_context()
    assert context.verify_mode==ssl.CERT_REQUIRED
    assert context.check_hostname
    assert context.minimum_version>=ssl.TLSVersion.TLSv1_2


def test_archive_refuses_unencrypted_url_and_redirect():
    from urllib.error import HTTPError
    from urllib.request import Request

    with pytest.raises(ValueError,match="Non-HTTPS"):
        i.open_archive(Request("http://example.invalid/archive.csv"))
    handler=i.HTTPSOnlyRedirectHandler()
    source=Request("https://example.invalid/archive.csv")
    with pytest.raises(HTTPError,match="Non-HTTPS"):
        handler.redirect_request(source,None,302,"Found",{},"http://example.invalid/archive.csv")
    redirected=handler.redirect_request(source,None,302,"Found",{},"https://archive.example.invalid/archive.csv")
    assert redirected.full_url=="https://archive.example.invalid/archive.csv"


def test_archive_reuses_verified_local_download_without_network(tmp_path,monkeypatch):
    archive=i.ARCHIVES[0]
    target=tmp_path/archive.filename
    target.write_bytes(b"already verified fixture")
    i.record(target,archive)
    def unexpected_network(*args,**kwargs):
        pytest.fail("A verified cached archive must not trigger a network request")
    monkeypatch.setattr(i,"open_archive",unexpected_network)
    assert i.fetch_archive(archive,tmp_path)==target


def test_archive_certificate_errors_have_no_insecure_retry(monkeypatch):
    import ssl
    from urllib.error import URLError
    from urllib.request import Request
    calls=[]
    class FailingOpener:
        def open(self,request,timeout):
            calls.append(request.full_url)
            raise URLError(ssl.SSLCertVerificationError("untrusted certificate"))
    monkeypatch.setattr(i,"build_opener",lambda *args: FailingOpener())
    with pytest.raises(OSError,match="No insecure retry"):
        i.open_archive(Request("https://example.invalid/archive.csv"))
    assert len(calls)==1
