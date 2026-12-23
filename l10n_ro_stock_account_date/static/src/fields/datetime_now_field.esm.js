import {DateTimeField, dateTimeField} from "@web/views/fields/datetime/datetime_field";
import {DateTimePicker} from "@web/core/datetime/datetime_picker";
import {Time} from "@web/core/l10n/time";
import {patch} from "@web/core/utils/patch";
import {registry} from "@web/core/registry";

const {DateTime} = luxon;

// DateTimePickerPopover validates its pickerProps against this same object.
DateTimePicker.props.l10nRoNowTime = {type: Boolean, optional: true};

patch(DateTimePicker.prototype, {
    /**
     * On an empty value Odoo proposes the current hour with 0 minutes, so a
     * date picked at 14:42 is saved as 14:00. With `l10nRoNowTime` the exact
     * current time is proposed instead.
     */
    getTimeValues(props) {
        const timeValues = super.getTimeValues(props);
        if (props.l10nRoNowTime) {
            const now = DateTime.local();
            timeValues.forEach((time, index) => {
                if (time && !this.values[index]) {
                    timeValues[index] = new Time({
                        hour: now.hour,
                        minute: now.minute,
                        second: now.second,
                    });
                }
            });
        }
        return timeValues;
    },
});

export class L10nRoDateTimeNowField extends DateTimeField {
    setup() {
        super.setup();
        // `state` is the picker's props object, kept across renders.
        this.state.l10nRoNowTime = true;
    }
}

registry.category("fields").add("l10n_ro_datetime_now", {
    ...dateTimeField,
    component: L10nRoDateTimeNowField,
});
