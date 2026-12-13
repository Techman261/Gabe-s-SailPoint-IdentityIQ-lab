# Starts the local IdentityIQ lab, each in its own window: MySQL, Tomcat, the mock APIs, Lab LDAP, Keycloak.
# Stop: Ctrl+C the Lab LDAP and DevTrack windows, close the Tomcat window (or run its bin\shutdown.bat), then
#   & 'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqladmin.exe' -u root --host=127.0.0.1 shutdown
$base = 'C:\Users\Techg\SailPoint'
Start-Process 'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqld.exe' -ArgumentList "--defaults-file=$base\mysql\my.ini", '--console'
Start-Sleep 5
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-21.0.12'
$env:CATALINA_HOME = "$base\apache-tomcat-9.0.118"
Start-Process "$base\apache-tomcat-9.0.118\bin\catalina.bat" -ArgumentList 'run'
# DevTrack mock REST API used by the "DevTrack" Web Services application
Start-Process python -ArgumentList '-I', "$base\mockapi\devtrack_api.py"
# HelpTrack mock ticketing API used by the "HelpTrack Ticketing" Web Services application
Start-Process python -ArgumentList '-I', "$base\helptrack\helptrack_api.py"
# Okta lab mock (Okta-compatible /api/v1 on port 8097) used by the "Lab Okta" application
Start-Process python -ArgumentList '-I', "$base\oktamock\okta_mock.py"
# CloudWorks SCIM 2.0 service provider (port 8098) used by the "CloudWorks (SCIM 2.0)" application
Start-Process python -ArgumentList '-I', "$base\scimmock\scim_server.py"
# VaultLab PAM vault (SCIM 2.0 + PAM extension, port 8099) used by the "VaultLab PAM" application
Start-Process python -ArgumentList '-I', "$base\pamvault\pam_vault.py"
# Practice SolarWinds Service Desk style API (port 8100) used by the "Lab SolarWinds Service Desk" application
Start-Process python -ArgumentList '-I', "$base\servicedesk\servicedesk_api.py"
# Practice Workday style REST API (port 8101, OAuth client in workday\workday_api.cfg) used by the "Lab Workday" application
Start-Process python -ArgumentList '-I', "$base\workday\workday_api.py"
# Lab LDAP directory (UnboundID in-memory server, port 1389) used by the "Lab LDAP" application.
# Bind DN and password are read from ldap\ldap.cfg; data reloads from ldap\lab-directory.ldif on every start.
$ldapCfg = @{}
Get-Content "$base\ldap\ldap.cfg" | Where-Object { $_ -match '^\s*([^#=]+?)\s*=\s*(.*)$' } | ForEach-Object { $ldapCfg[$Matches[1]] = $Matches[2] }
$ldapArgs = @('-cp', "`"$base\ldap\lib\unboundid-ldapsdk-7.0.6.jar`"", 'com.unboundid.ldap.listener.InMemoryDirectoryServerTool',
    '--baseDN', 'dc=lab,dc=local', '--port', '1389', '--ldifFile', "`"$base\ldap\lab-directory.ldif`"",
    '--additionalBindDN', "`"$($ldapCfg['bindDN'])`"", '--additionalBindPassword', "`"$($ldapCfg['bindPassword'])`"",
    '--accessLogToStandardOut')
foreach ($op in 'add', 'compare', 'delete', 'extended', 'modify', 'modify-dn', 'search') { $ldapArgs += @('--authenticationRequiredOperationType', $op) }
Start-Process "$env:JAVA_HOME\bin\java.exe" -ArgumentList $ldapArgs
# Keycloak 26 (port 8180, dev mode, data kept in keycloak\data): SAML sign-in to IdentityIQ (realm "lab")
# and the "Lab Keycloak" application. Admin console: http://127.0.0.1:8180/admin (user and password in keycloak\keycloak-lab.cfg).
# With Keycloak running, IdentityIQ sends you to Keycloak to sign in. Local IdentityIQ login: /identityiq/login.jsf?prompt=true
Start-Process "$base\keycloak\bin\kc.bat" -ArgumentList 'start-dev', '--http-port=8180', '--http-host=127.0.0.1'
Write-Host 'IdentityIQ takes ~2-3 minutes to deploy: http://localhost:8080/identityiq/login.jsf'
