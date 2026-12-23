"""The side of the login vault that the Browser page uses: cookies in and out of a browser,
one sign-in per site, and updates that never cost another site its cookies."""

from _paths import SERVER  # noqa: E402,F401  - puts server/ on sys.path
import json
import time

import pytest

import localefmt
import login_cookies
import screen_words
import secrets_store
from gate_kit import UserError
from login_vault import LoginVault
from routes.browser_setup import VaultDoor
from site_names import site_of


def test_site_of_groups_hosts_into_one_sign_in() -> None:
    expected_sites = {
        'banhang.shopee.vn': 'shopee.vn',
        '.shopee.vn': 'shopee.vn',
        'shop.abc.com.vn': 'abc.com.vn',
        'www.bbc.co.uk': 'bbc.co.uk',
        'a.b.example.com': 'example.com',
    }
    for host, site in expected_sites.items():
        assert site_of(host) == site
    assert site_of('127.0.0.1') == '127.0.0.1' and site_of('localhost') == 'localhost'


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
    kept = VaultDoor.from_browser(from_chromium)
    assert sorted(cookie['name'] for cookie in kept) == ['sid', 'tmp']
    assert all('size' not in cookie and 'priority' not in cookie for cookie in kept)
    assert {site_of(cookie['domain']) for cookie in kept} == {'shopee.vn'}


def test_cookies_to_the_browser_keep_host_only_cookies_host_only() -> None:
    domain_cookie, host_only_cookie = VaultDoor.to_browser(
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
                'secure': False,
                'httpOnly': False,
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
    return LoginVault(
        tmp_path,
        secrets_store.encrypt_required,
        secrets_store.decrypt,
        secrets_store.encryption_available,
        localefmt.chu,
        screen_words.words,
    )


def test_saving_from_the_browser_creates_and_updates_a_sign_in(tmp_path) -> None:
    vault = new_vault(tmp_path)
    cookies = VaultDoor.from_browser(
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
    created = vault.add('', cookies, 'https://banhang.shopee.vn/')
    assert (
        created['name'] == 'shopee.vn'
        and created['count'] == 1
        and 'SECRET' not in json.dumps(created)
    )
    assert b'SECRET' not in vault.path.read_bytes()
    with_second_cookie = cookies + VaultDoor.from_browser(
        [{'name': 'two', 'value': '2', 'domain': 'shopee.vn', 'path': '/', 'session': True}]
    )
    updated = vault.replace_sites(created['id'], with_second_cookie, {'shopee.vn'})
    assert updated['count'] == 2 and updated['id'] == created['id']
    with pytest.raises(UserError):
        vault.add('x', [])  # nothing is signed in yet
    with pytest.raises(UserError):
        vault.replace_sites('nope', cookies, {'shopee.vn'})
    vault.close()


def test_preload_picks_one_sign_in_per_site_even_when_the_ai_switch_is_off(
    tmp_path,
) -> None:
    vault = new_vault(tmp_path)
    cookies = VaultDoor.from_browser(
        [{'name': 'sid', 'value': '1', 'domain': '.shopee.vn', 'path': '/', 'session': True}]
    )
    working = vault.add('A', cookies)
    expired = vault.add('B', cookies)
    vault.record(working['id'], 'ok')
    vault.permit(working['id'], ai=False)
    vault.record(expired['id'], 'signed_out')
    picked = vault.one_per_site()
    assert list(picked) == ['shopee.vn'] and picked['shopee.vn']['id'] == working['id']
    vault.close()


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
        for cookie in vault.by_id(login_id)['cookies']
    }


def test_a_merge_over_the_cookie_limit_never_drops_another_sites_cookies(
    tmp_path,
) -> None:
    """A sign-in that is nearly full: Update refuses with a clear reason, and the
    save on stop keeps the stored copy instead of trimming cookies of a site the
    owner did not pick."""
    vault = new_vault(tmp_path)
    filler = [session_cookie(f'c{n}', 'v', '.big.vn') for n in range(login_cookies.MAX_COOKIES - 10)]
    nearly_full = vault.add(
        'Big', VaultDoor.from_browser(filler + [session_cookie('sid', 'OLD', '.shopee.vn')])
    )
    stored_before = stored_values(vault, nearly_full['id'])
    fresh = VaultDoor.from_browser([session_cookie(f's{n}', 'NEW', '.shopee.vn') for n in range(20)])
    with pytest.raises(UserError) as refusal:
        vault.replace_sites(nearly_full['id'], fresh, {'shopee.vn'})
    assert str(login_cookies.MAX_COOKIES) in str(refusal.value)
    assert vault.save_back(nearly_full['id'], fresh, sites={'shopee.vn'}) is False
    assert stored_values(vault, nearly_full['id']) == stored_before
    # Under the limit, the save goes through.
    assert vault.save_back(nearly_full['id'], fresh[:5], sites={'shopee.vn'}) is True
    stored_after = stored_values(vault, nearly_full['id'])
    assert len(stored_after) == login_cookies.MAX_COOKIES - 5 and stored_after[('s0', '.shopee.vn')] == 'NEW'
    assert ('sid', '.shopee.vn') not in stored_after and stored_after[('c0', '.big.vn')] == 'v'
    vault.close()


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
