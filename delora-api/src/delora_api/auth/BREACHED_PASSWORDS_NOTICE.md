# breached_passwords.txt.gz

Passwords that appear in public breach corpora, used by the password policy (I-33, ASVS 2.1.7).

- Source: SecLists, `Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt` and
  `Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt`
  (https://github.com/danielmiessler/SecLists), downloaded 2026-12-12. MIT License, Copyright (c)
  2018 Daniel Miessler.
- Kept: entries of 12 to 128 characters (shorter ones fail the length rule anyway), lower-cased,
  carriage returns removed, sorted and de-duplicated: 46,887 lines. Gzip level 9.
- The check is case-insensitive: a password is refused when its lower-case form is in the list.

To refresh it, repeat these steps and record the new date and count here.
