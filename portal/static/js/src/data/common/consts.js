export var EPROMS_MAIN_STUDY_ID = 0;
export var EMPRO_POST_TX_QUESTIONNAIRE_IDENTIFIER = "ironman_ss_post_tx";
//pre-existing translated text
export var DEFAULT_SERVER_DATA_ERROR = i18next.t(
  "Error retrieving data from server"
);
export var REQUIRED_PI_ROLES = ["staff", "staff_admin", "clinician"];
export var REQUIRED_PI_ROLES_WARNING_MESSAGE =
  i18next.t(`<p>An account with a Primary Investigator role must also have at least ONE of the following roles:</p>
            <ul>
                <li><b>Staff</b></li>
                <li><b>Admin Staff</b></li>
                <li><b>Clinician</b></li>
            </ul>`);
// <meta name="allowed-hosts" content="cirg.washington.edu,truenth.org"> in the template
// allowed host domains can come from a config variable
export const ALLOWED_HOSTS = (function () {
  const meta = document.querySelector('meta[name="allowed-hosts"]');
  const hosts = meta
    ? meta.content.split(",").map((host) => host.trim().toLowerCase()).filter(Boolean)
    : [];
  return hosts.length ? hosts : ["cirg.washington.edu", "truenth.org"]; // current defaults
})();
