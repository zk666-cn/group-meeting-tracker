<script setup>
defineProps({name:String,size:{type:Number,default:17}})
const paths={
  bell:['M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9','M10 21h4'],
  directions:['M4 5h6v6H4z','M14 13h6v6h-6z','M7 11v5h7','M10 8h7v5'],
  overview:['M3 3h7v7H3z','M14 3h7v7h-7z','M3 14h7v7H3z','M14 14h7v7h-7z'],
  meeting:['M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z','M7 3v4m10-4v4M3 11h18','M7 15h3m4 0h3'],
  tasks:['M9 5H5v16h14V5h-4','M9 3h6v4H9z','m7 13 2 2 4-4m-6 7h10'],
  history:['M3 11a9 9 0 1 1 2.6 7','M3 4v7h7','M12 7v5l3 2'],
  students:['M8 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z','M2 21v-3a6 6 0 0 1 12 0v3','M16 4a4 4 0 0 1 0 8m2 3a5 5 0 0 1 4 5v1'],
  mentors:['M12 3 2 8l10 5 10-5-10-5Z','M6 10v6c4 4 8 4 12 0v-6','M22 8v8'],
  edit:['m15 5 4 4','m4 16-1 5 5-1L21 7a2.8 2.8 0 0 0-4-4L4 16Z'],
  more:['M5 12h.01M12 12h.01M19 12h.01'],
  key:['M9 14a5 5 0 1 1 2-4L21 10v4h-3v3h-4v-3H9Z'],
  person:['M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z','M4 21v-1a8 8 0 0 1 16 0v1'],
  leave:['M9 4H4v16h5','M12 12h9m-4-4 4 4-4 4'],
  left:['m14 6-6 6 6 6'],right:['m10 6 6 6-6 6']
}
</script>
<template><svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" :stroke-width="name==='more'?4:1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path v-for="(d,i) in paths[name]||paths.person" :key="i" :d="d"/></svg></template>
