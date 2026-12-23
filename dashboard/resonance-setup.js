// Tells the goal cards and the Auto block about the open page: which brain, which chat, and how to
// reach the assistants tab. Load right after resonance-agent.js, before the page is ready.
(function () {
	'use strict';

	function openAssistants() {
		function open() {
			const page = window.NaotaWorkspace;
			if (page && page.openTab) window.NaotaWorkspace.openTab('agent');
			else window.NaotaNav.go('workspace');
		}
		// workspace.js belongs to a lazy group: load the group first.
		if (window.NaotaNapCham) window.NaotaNapCham.goi('congviec', open);
		else open();
	}

	window.NaotaResonance.configure({
		brain() {
			const chats = window.NaotaSessions;
			if (chats && chats.brain) return chats.brain();
			return (window.currentBrainPath && window.currentBrainPath()) || 'brain';
		},
		session() {
			const chats = window.NaotaSessions;
			return (chats && chats.current && chats.current()) || '';
		},
		openAgents: openAssistants,
	});
})();
