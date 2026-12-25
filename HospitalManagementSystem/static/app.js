// Ask before anything that cannot be undone. Without JavaScript the button simply works.
document.addEventListener('submit', (event) => {
  const question = event.submitter?.dataset.confirm;
  if (question && !confirm(question)) event.preventDefault();
});
