// Demoprofielen: één plek, gebruikt door de webinterface (app.js) en het dashboard (dashboard.js).
// Elke film is [movieId, titel zoals in movies.csv].
const DEMO_PROFILES = {
  family: {
    label: "Family & animation",
    movies: [[1, "Toy Story (1995)"], [364, "Lion King, The (1994)"], [6377, "Finding Nemo (2003)"], [4886, "Monsters, Inc. (2001)"]],
  },
  scifi: {
    label: "Sci-fi",
    movies: [[2571, "Matrix, The (1999)"], [260, "Star Wars: Episode IV - A New Hope (1977)"], [1214, "Alien (1979)"], [541, "Blade Runner (1982)"]],
  },
  crime: {
    label: "Crime classics",
    movies: [[858, "Godfather, The (1972)"], [296, "Pulp Fiction (1994)"], [1213, "Goodfellas (1990)"], [593, "Silence of the Lambs, The (1991)"]],
  },
  romance: {
    label: "Romance",
    movies: [[2671, "Notting Hill (1999)"], [597, "Pretty Woman (1990)"], [1307, "When Harry Met Sally... (1989)"], [539, "Sleepless in Seattle (1993)"]],
  },
};
