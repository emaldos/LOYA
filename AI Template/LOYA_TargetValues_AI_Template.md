# LOYA Target Values AI Template

## 1. Prompt For AI
Rewrite the user's element names into LOYA Target Values JSON.
Return only the JSON object from section 2.
Each key is an element name, the {Name} placeholder that commands use.
Priority is a number from 0 to 65535.
Use manual true only when the value should stay manually controlled.
The settings below are optional. Leave one out to keep what LOYA already has:
- value_type: text, path, ipv4, ipv6, ip, cidr, hostname, domain, url, email, port, interface or secret.
- multi: true when a profile may give several values to one run.
- multi_mode: join (one run with every value, joined by separator) or each (one run per value).
- separator: 1 to 8 characters placed between joined values, 
 for a new line.
- choices: values offered for every profile, such as wordlist paths.
- feeds: the profile fields the element reads its values from, as section.field (network.ipv4_addresses, hosts.ipv4_addresses) or ports.
Built-in elements (IPv4, Ports, URL, Wordlist and the others) keep their type and feeds; for them only choices are added.
Keep JSON valid with double quotes.

## 2. Exact Import Format
```json
{
  "URL": {
    "priority": 0
  },
  "IP": {
    "priority": 10,
    "manual": true,
    "value_type": "ipv4",
    "multi": false,
    "feeds": ["network.ipv4_addresses", "hosts.ipv4_addresses"]
  },
  "Wordlist": {
    "priority": 20,
    "choices": ["/usr/share/wordlists/rockyou.txt"]
  }
}
```
