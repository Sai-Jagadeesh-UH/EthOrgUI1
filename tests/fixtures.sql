INSERT INTO homes VALUES ('home-1', 'SHAH, Brenda - Sample Home');
INSERT INTO home_versions(home_id,address,home_operation) VALUES ('home-1','Original address',NULL);
INSERT INTO clients VALUES ('client-1',X'010203');
INSERT INTO referral_sources VALUES ('ref-1','Demo Referral Partner 01');
INSERT INTO client_versions(client_id,client_name,client_mask,region,county,referral_source_id)
VALUES ('client-1','Montgomery, Kara','Sample mask','20','Sample County 01','ref-1');
INSERT INTO programs VALUES ('program-1','Mock Care Program 01');
INSERT INTO levels_of_care VALUES ('loc-1','Mock Service Level 01');
INSERT INTO case_managers VALUES ('cm-1','Smith Dennis');
INSERT INTO offices VALUES ('office-1','Demo Office - Central Texas');
INSERT INTO records(home_version_id,client_version_id,program_id,loc_id,case_manager_id,office_id,reported_age,is_respite,start_date,end_date,home_rate_cents,agency_rate_cents)
VALUES (1,1,'program-1','loc-1','cm-1','office-1',12,0,'2027-01-15','2027-01-30',13121,12858);
