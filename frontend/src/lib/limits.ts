// Input limits of the whole system. They are the same numbers as backend/common/limits.py:
// the browser stops typing at the limit and the API checks it again.
export const PASSWORD_MAX = 64; // characters (the minimum, 8, is checked by the server)
export const ENROLLMENT_MAX = 30; // characters of a matrícula
export const SEARCH_MAX = 100; // characters in any search box
export const LONG_TEXT_MAX = 2000; // characters in descriptions, causes, observations and trips
