from Cores.Services.tools.integrations import osint_common as _common
INTEGRATION=_common.integration("dnsx","dnsx output","dnsx",("dnsx",),"Reads dnsx JSON lines (-json): hosts with the addresses and names it resolved.","This is not dnsx output. Run dnsx with -json and import its JSON lines.","passive",("The DNS resolvers dnsx is set to use.",),"The names in the input list.",inputs=("domain",))
