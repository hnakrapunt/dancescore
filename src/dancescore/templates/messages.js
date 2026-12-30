// What the page says, from data/messages.yaml. The build puts in the ones its scripts name.
const MESSAGES=__MESSAGES__;
/** A message with its values in their places.
    @param {string} name @param {Record<string,unknown>} [values] */
const message=(name,values={})=>MESSAGES[name].replace(/{([a-z]+)}/g,(_,key)=>String(values[key]));
