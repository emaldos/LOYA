# LOYA Profiles AI Template

## 1. Prompt For AI
Rewrite what the user gives you about their targets (hosts, organizations, web applications, networks) into LOYA Profiles JSON.
Return only the JSON object of section 2, valid JSON with double quotes.
Each entry of profiles is one profile: a name (unique), a kind (host, organization, web_application, network or custom), engagement_status (not_started, in_progress, compromised or reported) and profile.
- profile.fields: the fields of single sections, keyed "section.field" (company.company_name). A list field takes a list of values, any other field one value.
- profile.records: the records of repeatable sections, keyed by the section id (hosts, employees). Each record is {"id": "r_000000000001", "fields": {"field id": value}}. Give every record an id: r_ and 12 characters from 0 to 9 and a to f, unique in the file. A record_ref field holds the id of a record of the section it names, a record_ref_list field a list of ids. The title field of a section is required.
- profile.ports: {"port", "protocol" (tcp, udp or sctp), "status" (open, filtered, closed, unknown, open|filtered or closed|filtered), "service", "product", "version", "host_id" (the id of a hosts record, or empty for the profile itself)}.
- profile.element_values: values for elements that read no field, keyed by the element name, for example {"Wordlist": ["/usr/share/wordlists/rockyou.txt"]}. Most values belong in fields.
- Use only the section and field ids of section 3. A select field takes exactly one of its options, a multi_select field a list of them. Dates are YYYY-MM-DD, URLs start with a scheme such as https://.
Data handling:
- Work contact data only: work emails, work phone numbers, job titles, work account names. Never private addresses, birth dates, government ID numbers or private phone numbers.
- HR data as categories only (hr_data_reviewed, data_categories), never the data itself.
- No secrets anywhere: no passwords, hashes, tokens, keys or Wi-Fi keys. The operator keeps credentials in Loot.
- Leave out what you do not know. Never invent a value.

## 2. Exact Import Format
```json
{
  "format": "loya-profiles",
  "version": 2,
  "exported_at": "",
  "app_version": "4.0.0",
  "catalog_schema": 1,
  "elements": [],
  "port_statuses": [],
  "profiles": [
    {
      "id": "",
      "name": "ACME Corp",
      "kind": "organization",
      "engagement_status": "not_started",
      "created": "",
      "updated": "",
      "profile": {
        "fields": {
          "company.company_name": "ACME Corp",
          "company.industry": "Logistics",
          "online.domains": [
            "acme.example"
          ],
          "online.websites": [
            "https://www.acme.example"
          ],
          "network.ipv4_ranges": [
            "203.0.113.0/24"
          ]
        },
        "records": {
          "departments": [
            {
              "id": "r_000000000001",
              "fields": {
                "department_name": "IT",
                "business_function": "Operations"
              }
            }
          ],
          "employees": [
            {
              "id": "r_000000000002",
              "fields": {
                "full_name": "Alex Example",
                "job_title": "IT manager",
                "department": "r_000000000001",
                "work_emails": [
                  "alex@acme.example"
                ]
              }
            }
          ],
          "hosts": [
            {
              "id": "r_000000000003",
              "fields": {
                "host_name": "web01",
                "host_type": "Server",
                "ipv4_addresses": [
                  "203.0.113.10"
                ],
                "hostnames": [
                  "web01.acme.example"
                ]
              }
            }
          ]
        },
        "ports": [
          {
            "port": 443,
            "protocol": "tcp",
            "status": "open",
            "service": "https",
            "product": "nginx",
            "version": "1.24.0",
            "host_id": "r_000000000003"
          }
        ],
        "element_values": {},
        "extra": []
      }
    }
  ]
}
```

## 3. Field Guide
Kinds and the sections they show:
- host: overview, online, network, ports, domains, certificates, applications, identity, kerberos_tickets, scope, findings, evidence
- organization: overview, company, online, social_accounts, locations, departments, employees, vendors, network, ports, asns, segments, hosts, domains, certificates, wireless, ot_systems, applications, repositories, cloud, identity, identity_policy, ad_domains, ad_users, ad_groups, ad_computers, kerberos_tickets, mail_comms, data_holdings, research, backups, documents, physical_systems, scope, controls, findings, evidence, incidents, breaches
- web_application: overview, online, applications, domains, certificates, network, hosts, ports, cloud, identity, repositories, scope, findings, evidence
- network: overview, network, segments, hosts, ports, asns, wireless, domains, ot_systems, backups, identity, ad_domains, ad_users, ad_groups, ad_computers, kerberos_tickets, scope, findings, evidence
- custom: overview, company, online, social_accounts, locations, departments, employees, vendors, network, ports, asns, segments, hosts, domains, certificates, wireless, ot_systems, applications, repositories, cloud, identity, identity_policy, ad_domains, ad_users, ad_groups, ad_computers, kerberos_tickets, mail_comms, data_holdings, research, backups, documents, physical_systems, scope, controls, findings, evidence, incidents, breaches
Option sets:
- @review: Not reviewed, In place, Partial, Missing, Unknown
- @yesno: Yes, No, Unknown
- @severity: Informational, Low, Medium, High, Critical
- @environment: Production, Staging, Development, Test, Unknown
- @verification: Observed, Suspected, Confirmed, Inconclusive, False positive
- @remediation: New, In review, In progress, Resolved, Accepted
- @encryption: Encrypted, Partially encrypted, Not encrypted, Unknown
- @enabled: Enabled, Disabled, Unknown
- @control: Not reviewed, Effective, Partial, Gap, Not applicable
- @training: Completed, Pending, Overdue, Unknown
- @account_status: Active, Disabled, Locked, Expired, Unknown
Sections (field id, type, options or the section a record_ref points to):
- overview (fields overview.<field>): description textarea; tags list; client text; assessor text; priority select (Low, Normal, High, Critical); notes textarea
- company (fields company.<field>): company_name text; legal_name text; trading_names list; company_tags list; company_type select (Private, Public, Government, Non-profit, Educational, Other); industry text; business_activities list; company_size select (1-10, 11-50, 51-200, 201-1000, 1001-5000, 5001+); employee_count number; registration_number text; licensing_authority text; license_type text; license_numbers list; license_expiry date; parent_company text; subsidiaries list; affiliates list; headquarters text; registered_address textarea; country text; city text; operating_countries list; main_phone_numbers phone_list; business_emails email_list; security_contact text; support_contact text; technologies_in_use list
- online (fields online.<field>): websites url_list; domains domain_list; blogs url_list; developer_accounts url_list; press_releases url_list; public_filings list; annual_reports list; product_announcements list; release_schedule textarea
- social_accounts (records, title account_name): account_name text; platform select (LinkedIn, Facebook, X, Instagram, YouTube, TikTok, GitHub, GitLab, Bitbucket, Other); other_platform text; handle text; profile_url url; account_type select (Company, Business unit, Professional); owning_department record_ref -> departments; employee record_ref -> employees; verification_status select (Verified, Unverified, Archived)
- locations (records, title location_name): location_name text; site_tag text; location_type select (Headquarters, Branch, Office, Data center, Warehouse, Remote site, Other); address textarea; city text; region text; country text; ownership select (Owned, Leased, Shared); property_owner text; operating_hours text; site_contact record_ref -> employees; owning_business_unit record_ref -> departments; visitor_registration select @review; badge_system text; badge_issuance select @review; badge_revocation select @review; restricted_area_types list; cctv_coverage select @review; cctv_retention text; physical_access_review date; equipment_room_access textarea; environmental_monitoring list; smart_building_systems list
- departments (records, title department_name): department_name text; department_tag text; business_function text; parent_department record_ref -> departments; department_head record_ref -> employees; responsible_team text; supported_locations record_ref_list -> locations; shared_mailboxes email_list; owned_systems list; business_data_categories list
- employees (records, title full_name): full_name text; preferred_name text; employee_reference text; job_title text; department record_ref -> departments; manager record_ref -> employees; primary_location record_ref -> locations; work_emails email_list; work_phones phone_list; work_extension text; professional_profiles url_list; employment_type select (Employee, Contractor, Temporary staff, Consultant); employment_status select (Active, On leave, Former employee, Unknown); privileged_role select (None, IT admin, Domain admin, DBA, Cloud admin, Other); work_account_names list; hr_data_reviewed multi_select (Birth details, Government identification, Address history, Personal contact details); hr_data_custodian text; access_review_status select @review; retention_period text; redacted_evidence_reference text; onboarding_status select @review; offboarding_status select @review; awareness_training select @training
- vendors (records, title vendor_name): vendor_name text; vendor_type select (Supplier, Partner, Contractor, MSP, Cloud provider, Outsourced helpdesk, Other); service_provided text; vendor_domains domain_list; vendor_contact text; owning_department record_ref -> departments; contract_reference text; contract_expiry date; supported_locations record_ref_list -> locations; connected_systems list; third_party_apis url_list; software_dependencies list; vendor_access_type select (None, Remote, On-site, API, Federated, Unknown); data_handling_scope textarea; last_assurance_review date
- network (fields network.<field>): ipv4_addresses ipv4_list; ipv6_addresses ipv6_list; ipv4_ranges cidr_list; ipv6_ranges cidr_list; hostnames hostname_list; subdomains domain_list; asn list; network_zones list; dns_resolvers ip_list; wifi_ssids list; remote_access multi_select (VPN, RDP, SSH, Citrix, VNC, Other); remote_access_policy textarea; firewall_policy_reference text; network_diagram_reference text; segmentation_notes textarea
- ports (ports): use profile.ports
- asns (records, title asn): asn text; holder text; country text; registry select (ARIN, RIPE NCC, APNIC, LACNIC, AFRINIC, Other); ranges cidr_list; source_note text
- segments (records, title segment_name): segment_name text; location record_ref -> locations; zone text; vlan_id number; ipv4_cidrs cidr_list; ipv6_cidrs cidr_list; gateways ip_list; dhcp_ranges list; network_owner record_ref -> employees; notes textarea
- hosts (records, title host_name): host_name text; host_type select (Server, Workstation, Laptop, Mobile device, Router, Switch, Firewall, Wireless access point, Printer, IoT, Industrial controller, Virtual machine, Domain controller, Other); environment select @environment; host_status select (Up, Down, Unknown); ipv4_addresses ipv4_list; ipv6_addresses ipv6_list; hostnames hostname_list; mac_addresses mac_list; asset_tag text; segment record_ref -> segments; location record_ref -> locations; owner record_ref -> employees; technical_contact record_ref -> employees; owning_department record_ref -> departments; hosting_provider record_ref -> vendors; operating_system text; os_version text; manufacturer text; model text; serial_number text; firmware_version text; installed_software list; patch_status select (Current, Behind, Unsupported, Unknown); endpoint_protection select @enabled; disk_encryption select @encryption; support_status select (Supported, End of life, Unknown); criticality select (Low, Medium, High, Critical); assigned_role text; lifecycle_status select (Planned, In service, Spare, Retiring, Retired, Unknown); auth_device_type select (None, FIDO2 security key, Smart card, OTP token, TPM, Biometric reader, Other); notes textarea
- domains (records, title domain_name): domain_name text; registrar text; registration_date date; expiry_date date; name_servers hostname_list; mail_providers list; subdomains domain_list; dns_records list; spf_record text; dkim_selectors list; dmarc_policy text; dnssec_status select @enabled; technical_owner record_ref -> employees
- certificates (records, title common_name): common_name text; subject_alt_names domain_list; issuer text; serial_number text; sha256_fingerprint text; valid_from date; valid_until date; linked_host record_ref -> hosts; linked_domain record_ref -> domains; renewal_status select @review; configuration_status select (Good, Weak, Expired, Self-signed, Unknown)
- wireless (records, title network_name): network_name text; ssid text; bssids mac_list; location record_ref -> locations; segment record_ref -> segments; purpose select (Corporate, Guest, IoT, Management, Other); authentication_mode select (Open, WEP, WPA2-PSK, WPA2-Enterprise, WPA3-SAE, WPA3-Enterprise, Other); frequency_bands multi_select (2.4 GHz, 5 GHz, 6 GHz); hidden select @yesno; guest_isolation select @yesno; encryption_details text; channels list; client_macs mac_list
- ot_systems (records, title system_name): system_name text; system_type select (PLC, SCADA, HMI, DCS, Historian, Building automation, Other); network_zone text; segment record_ref -> segments; remote_access_review select @review; notes textarea
- applications (records, title application_name): application_name text; application_type select (Website, API, Internal portal, Mobile app, Desktop, Mail, VoIP, Knowledge base or Wiki, Other); environment select @environment; urls url_list; api_base_urls url_list; product_version text; technology_stack list; authentication_methods multi_select (Password, MFA, SSO SAML, OAuth OIDC, API key, Certificate, None, Other); api_documentation text; business_owner record_ref -> employees; owning_department record_ref -> departments; hosting_host record_ref -> hosts; location record_ref -> locations; provider record_ref -> vendors; integrations list; dependencies list; change_log url; api_endpoints list; mobile_platform select (Android, iOS, Other); package_identifier text; mobile_permissions list
- repositories (records, title repository_name): repository_name text; repository_url url; platform select (GitHub, GitLab, Bitbucket, Azure DevOps, Other); visibility select (Private, Internal, Public); application record_ref -> applications; code_owner record_ref -> employees; default_branch text; languages list; packages list; build_platform text; artifact_registry text; secret_scanning select @enabled; access_policy textarea
- cloud (records, title resource_name): resource_name text; provider select (AWS, Azure, Google Cloud, Oracle Cloud, IBM Cloud, Alibaba Cloud, Microsoft 365, Google Workspace, Other); tenant_name text; tenant_id text; subscription text; regions list; service_type select (Compute, Storage, Database, Managed identity, Collaboration, Other); resource_identifier text; resource_urls url_list; storage_buckets list; sharing_policy text; external_access select @review; public_link_review select @review; oauth_applications list; granted_permissions list; consent_review_date date; service_accounts list; role_assignments list; credential_rotation select @review
- identity (records, title account_name): account_name text; account_type select (Employee, Service, Shared, Emergency, Admin); directory select (Active Directory, Microsoft Entra ID, Google Workspace, Okta, LDAP, Local, Business application, Other); domain_or_tenant text; account_owner record_ref -> employees; application record_ref -> applications; business_roles list; groups list; privileged select @yesno; account_status select @account_status; mfa_status select (Enrolled, Not enrolled, Unknown); mfa_methods multi_select (Authenticator app, SMS, Hardware key, Push, Phone call, Other); recovery_policy text; last_access_review date; access_approver record_ref -> employees; credential_exposure select (None known, Reported, Confirmed, Rotated)
- identity_policy (fields identity_policy.<field>): directory_services multi_select (Active Directory, Microsoft Entra ID, Google Workspace, Okta, LDAP, Other); ad_domain_fqdns domain_list; ad_netbios_names list; ldap_base_dns list; password_policy textarea; mfa_coverage select (Full, Partial, None, Unknown); account_recovery textarea; session_policy textarea; key_management textarea; credential_rotation select @review; helpdesk_verification textarea
- ad_domains (records, title domain_name): domain_name text; domain_sid text; functional_level text; control_from list
- ad_users (records, title account_name): account_name text; sam_account_name text; display_name text; domain text; object_sid text; enabled select @yesno; admin_count select @yesno; has_spn select @yesno; service_principal_names list; dont_require_preauth select @yesno; unconstrained_delegation select @yesno; password_last_set date; last_logon date; primary_group text; control_from list
- ad_groups (records, title group_name): group_name text; domain text; object_sid text; high_value select @yesno; member_count number; members list; control_from list
- ad_computers (records, title computer_name): computer_name text; domain text; object_sid text; operating_system text; enabled select @yesno; unconstrained_delegation select @yesno; laps select @yesno; local_admins list; sessions list; control_from list
- kerberos_tickets (records, title ticket_name): ticket_name text; client_principal text; service_principal text; realm text; ticket_type select (TGT, Service ticket, Keytab key); encryption_type text; valid_from date; valid_until date; expires_at text; renew_until date; key_version text; source_format text
- mail_comms (records, title platform_name): platform_name text; service_type select (Email, Webmail, Collaboration, VoIP, SMS gateway, Messaging gateway, Other); provider record_ref -> vendors; mail_domains domain_list; mx_hosts hostname_list; webmail_urls url_list; sip_domains list; sip_servers hostname_list; mail_relays hostname_list; internal_platforms list; audit_logging select @enabled; anti_spoofing select @review; mail_header_review select @review; gateway_access_controls select @review
- data_holdings (records, title dataset_name): dataset_name text; business_function select (HR, Finance, Payroll, Healthcare, Insurance, Customer, Marketing, Research, Operations, Legal, Procurement, Logistics, Benefits, Loyalty, Trading, Other); platform text; system_of_record record_ref -> applications; data_categories list; classification select (Public, Internal, Confidential, Restricted); data_owner record_ref -> employees; department record_ref -> departments; storage_regions list; retention_period text; encryption select @encryption; access_controls textarea; approval_workflow textarea; audit_logging select @enabled; requirements list
- research (records, title program_name): program_name text; design_category text; department record_ref -> departments; data_owner record_ref -> employees; proprietary_software list; repositories record_ref_list -> repositories; ai_models list; training_data_categories list; classification select (Public, Internal, Confidential, Restricted); sharing_policy text; access_controls textarea; retention_period text; release_timeline textarea
- backups (records, title system_name): system_name text; platform text; database_platform text; file_servers hostname_list; protected_hosts record_ref_list -> hosts; storage_location text; frequency text; encryption select @encryption; storage_classification select (Public, Internal, Confidential, Restricted); retention text; recovery_time_objective text; recovery_point_objective text; last_restore_test date; restore_result select (Passed, Failed, Not tested)
- documents (records, title title): title text; document_type select (Public filing, License, Annual report, Contract, Press release, Policy, Technical design, Research paper, Market research, Government tender or contract, Image, Other); publisher text; publication_date date; public_url url; metadata_summary textarea; file_hash text; redaction_status select (Redacted, Not needed, Pending); authors list; software list; internal_paths list; evidence_uid text
- physical_systems (records, title system_name): system_name text; system_type select (Badge access, CCTV, Door controller, Building automation, Environmental sensor, Smart meter, Other); location record_ref -> locations; networked_host record_ref -> hosts; vendor record_ref -> vendors; firmware_version text; record_retention text; last_review date
- scope (fields scope.<field>): assessment_name text; assessment_owner text; authorization_reference text; approved_scope textarea; included_ranges cidr_list; included_domains domain_list; included_urls url_list; included_sites record_ref_list -> locations; included_hosts record_ref_list -> hosts; included_applications record_ref_list -> applications; included_environments multi_select @environment; included_companies list; excluded_assets list; excluded_ranges cidr_list; excluded_domains domain_list; excluded_urls url_list; test_windows list; exclusions textarea; start_date date; end_date date; review_window text; emergency_contact text; authorized_sources list; evidence_classification select (Public, Internal, Confidential, Restricted); retention_date date
- controls (fields controls.<field>): identity_access select @control; mfa select @control; account_recovery select @control; helpdesk_verification select @control; network_segmentation select @control; external_exposure select @control; cloud_sharing select @control; endpoint_protection select @control; backup_protection select @control; patch_management select @control; software_dependencies select @control; vendor_access select @control; employee_privacy select @control; hr_record_handling select @control; security_awareness select @control; encryption select @control; monitoring select @control; incident_response select @control; regulatory_controls select @control
- findings (records, title title): title text; severity select @severity; status select @remediation; verification select @verification; category select (Configuration, Missing patch, Unsupported software, Access control, Authentication, Encryption, Public exposure, Data handling, Physical, Other); affected_hosts record_ref_list -> hosts; affected_applications record_ref_list -> applications; affected_cloud_resources record_ref_list -> cloud; affected_locations record_ref_list -> locations; affected_company text; evidence record_ref_list -> evidence; discovery_date date; report_link text; control text; business_impact textarea; remediation_owner text; corrective_action textarea; target_date date; retest_result text
- evidence (records, title title): title text; source_type select (Scan output, Log, Screenshot, Document, Public source, Interview, Other); source_reference text; log_type select (Access, Authentication, Error, Mail, Application, System, Commit, Other); metadata_type select (Document properties, Image EXIF, File hash, Certificate details, Diagnostic report, Other); evidence_link text; observation_date date; verification select @verification; file_hash text; redaction_status select (Redacted, Not needed, Pending); access_classification select (Public, Internal, Confidential, Restricted); custodian text; retention_date date; dump_handling select @review
- incidents (records, title title): title text; exposure_type select (Unintended public sharing, Backup exposure, Reported credential exposure, Reported unauthorized access, Other); affected_hosts record_ref_list -> hosts; affected_accounts record_ref_list -> identity; affected_data list; discovery_date date; verification select @verification; incident_reference text; containment_status select (Not started, In progress, Contained, Unknown); credential_rotation select (Not needed, Pending, Done, Unknown); closure_date date
- breaches (records, title breach_name): breach_name text; breach_date date; discovered_date date; data_classes multi_select (Email addresses, Usernames, Passwords, Password hashes, Names, Phone numbers, Job titles, IP addresses, Security questions, Other); affected_employees record_ref_list -> employees; affected_accounts record_ref_list -> identity; source_reference text; verification select @verification; loot_ids list
