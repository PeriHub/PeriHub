import { redirect } from '@sveltejs/kit';

/** Link to the workspace with the AM focus; without the licence it opens as General. */
export const load = () => redirect(307, '/perihub?focus=am');
