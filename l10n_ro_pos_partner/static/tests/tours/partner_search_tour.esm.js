import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import {negateStep} from "@point_of_sale/../tests/generic_helpers/utils";
import {registry} from "@web/core/registry";

const anafButton = ".modal button:contains('Create from ANAF')";

/** Type in the search, without pressing Enter. */
function typeSearch(value) {
    return {
        content: `type "${value}" in the customer search`,
        trigger: ".modal-dialog .input-group input",
        run: `edit ${value}`,
    };
}

registry.category("web_tour.tours").add("L10nRoPosPartnerSearchTour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.clickPartnerButton(),

            // A phone number is not a CUI, and a customer the till did not
            // load is fetched from the server without pressing Enter.
            typeSearch("0712 345 678"),
            {
                content: "the customer is found by phone",
                trigger: ".partner-list .partner-line:contains('Phone Customer')",
            },
            negateStep({content: "no ANAF offer", trigger: anafButton}),

            // A CUI nobody has on file: ANAF is offered once the server has
            // answered too.
            typeSearch("30834857"),
            {content: "ANAF is offered", trigger: anafButton},
        ].flat(Infinity),
});
