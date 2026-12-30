/**
 * The checks of the forms, without the library's faster way: it makes code out of a text, which the
 * console's security rule forbids (`script-src 'self'`), and every form left a violation in the
 * browser's log. Forms take `z` from here.
 */
import { z } from "zod";

z.config({ jitless: true });

export { z };
