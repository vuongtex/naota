"""The side of server/login_vault.py that the Browser page uses: cookies in and out of a browser,
one sign-in per site, and updates that never cost another site its cookies."""

from _paths import SERVER  # noqa: E402,F401  - puts server/ on sys.path
import json
import time

import pytest

import login_vault as lv


def test_site_of_groups_hosts_into_one_sign_in() -> None:
    expected_sites = {
        'banhang.shopee.vn': 'shopee.vn',
        '.shopee.vn': 'shopee.vn',
        'shop.abc.com.vn': 'abc.com.vn',
        'www.bbc.co.uk': 'bbc.co.uk',
        'a.b.example.com': 'example.com',
    }
    for host, site in expected_sites.items():
        assert lv.site_of(host) == site
    assert lv.site_of('127.0.0.1') == '127.0.0.1' and lv.site_of('localhost') == 'localhost'


def test_cookies_from_the_browser_skip_expired_and_partitioned() -> None:
    now = time.time()
    from_chromium = [
        {
            'name': 'sid',
            'value': 'v1',
            'domain': '.shopee.vn',
            'path': '/',
            'expires': now + 3600,
            'httpOnly': True,
            'secure': True,
            'session': False,
            'sameSite': 'None',
            'size': 5,
            'priority': 'Medium',
        },
        {
            'name': 'old',
            'value': 'x',
            'domain': 'shopee.vn',
            'path': '/',
            'expires': now - 10,
            'session': False,
        },
        {
            'name': 'embed',
            'value': 'y',
            'domain': 'ads.example',
            'path': '/',
            'expires': -1,
            'session': True,
            'partitionKey': {'topLevelSite': 'https://shopee.vn'},
        },
        {
            'name': 'tmp',
            'value': 'z',
            'domain': 'banhang.shopee.vn',
            'path': '/a',
            'expires': -1,
            'session': True,
        },
    ]
    kept = lv.from_browser(from_chromium, now)
    assert sorted(cookie['name'] for cookie in kept) == ['sid', 'tmp']
    assert all('size' not in cookie and 'priority' not in cookie for cookie in kept)
    assert lv.sites_of(kept) == ['shopee.vn']


def test_cookies_to_the_browser_keep_host_only_cookies_host_only() -> None:
    domain_cookie, host_only_cookie = lv.to_browser(
        [
            {
                'name': 'a',
                'value': '1',
                'domain': '.shopee.vn',
                'path': '/',
                'expires': time.time() + 99,
                'secure': True,
                'httpOnly': True,
                'sameSite': 'None',
            },
            {
                'name': 'b',
                'value': '2',
                'domain': 'banhang.shopee.vn',
                'path': '/x',
                'expires': -1,
                'sameSite': 'None',
            },
        ]
    )
    assert (
        domain_cookie['domain'] == '.shopee.vn'
        and 'url' not in domain_cookie
        and domain_cookie['expires'] > 0
    )
    assert (
        host_only_cookie['url'] == 'https://banhang.shopee.vn/x'
        and 'domain' not in host_only_cookie
        and 'expires' not in host_only_cookie
    )
    # Chromium refuses SameSite=None without Secure, so it becomes Lax.
    assert host_only_cookie['sameSite'] == 'Lax'


def new_vault(tmp_path):
    return lv.LoginVault(lv.LoginVaultDeps(state_dir=lambda: tmp_path, has_session=lambda r: True))


def test_saving_from_the_browser_creates_and_updates_a_sign_in(tmp_path) -> None:
    vault = new_vault(tmp_path)
    cookies = lv.from_browser(
        [
            {
                'name': 'sid',
                'value': 'SECRET',
                'domain': '.shopee.vn',
                'path': '/',
                'expires': time.time() + 3600,
                'session': False,
                'secure': True,
            }
        ]
    )
    created = vault.create_from_cookies('', cookies, 'https://banhang.shopee.vn/')
    assert (
        created['name'] == 'shopee.vn'
        and created['count'] == 1
        and 'SECRET' not in json.dumps(created)
    )
    assert 'SECRET' not in vault.store.get(created['id'])['cookies_enc']
    with_second_cookie = cookies + lv.from_browser(
        [{'name': 'two', 'value': '2', 'domain': 'shopee.vn', 'path': '/', 'session': True}]
    )
    updated = vault.replace_from_cookies(created['id'], with_second_cookie)
    assert updated['count'] == 2 and updated['id'] == created['id']
    with pytest.raises(lv.VaultError):
        vault.create_from_cookies('x', [])  # nothing is signed in yet
    with pytest.raises(lv.VaultError):
        vault.replace_from_cookies('nope', cookies)
    vault.store.close()


def test_preload_picks_one_sign_in_per_site_even_when_the_ai_switch_is_off(
    tmp_path,
) -> None:
    vault = new_vault(tmp_path)
    cookies = lv.from_browser(
        [{'name': 'sid', 'value': '1', 'domain': '.shopee.vn', 'path': '/', 'session': True}]
    )
    working = vault.create_from_cookies('A', cookies)
    expired = vault.create_from_cookies('B', cookies)
    vault.store.update(working['id'], status='ok', allow_ai=0)
    vault.store.update(expired['id'], status='expired')
    picked = vault.pick_per_site()
    assert list(picked) == ['shopee.vn'] and picked['shopee.vn'][0]['id'] == working['id']
    vault.store.close()


def session_cookie(name, value, domain):
    return {
        'name': name,
        'value': value,
        'domain': domain,
        'path': '/',
        'session': True,
        'secure': True,
    }


def stored_values(vault, login_id):
    """{(name, domain): value} of the cookies a sign-in holds, decrypted."""
    return {
        (cookie['name'], cookie['domain']): cookie['value']
        for cookie in lv._decrypt(vault.store.get(login_id)['cookies_enc'])
    }


def test_a_merge_over_the_cookie_limit_never_drops_another_sites_cookies(
    tmp_path,
) -> None:
    """A sign-in that is nearly full: Update refuses with a clear reason, and the
    save on stop keeps the stored copy instead of trimming cookies of a site the
    owner did not pick."""
    vault = new_vault(tmp_path)
    filler = [session_cookie(f'c{n}', 'v', '.big.vn') for n in range(lv.MAX_COOKIES - 10)]
    nearly_full = vault.create_from_cookies(
        'Big', lv.from_browser(filler + [session_cookie('sid', 'OLD', '.shopee.vn')])
    )
    stored_before = stored_values(vault, nearly_full['id'])
    fresh = lv.from_browser([session_cookie(f's{n}', 'NEW', '.shopee.vn') for n in range(20)])
    with pytest.raises(lv.VaultError) as refusal:
        vault.replace_from_cookies(nearly_full['id'], fresh, {'shopee.vn'})
    assert str(lv.MAX_COOKIES) in str(refusal.value)
    assert vault.save_browser_cookies(nearly_full['id'], fresh, {'shopee.vn'}) is False
    assert stored_values(vault, nearly_full['id']) == stored_before
    # Under the limit, the save goes through.
    assert vault.save_browser_cookies(nearly_full['id'], fresh[:5], {'shopee.vn'}) is True
    stored_after = stored_values(vault, nearly_full['id'])
    assert len(stored_after) == lv.MAX_COOKIES - 5 and stored_after[('s0', '.shopee.vn')] == 'NEW'
    assert ('sid', '.shopee.vn') not in stored_after and stored_after[('c0', '.big.vn')] == 'v'
    vault.store.close()


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
